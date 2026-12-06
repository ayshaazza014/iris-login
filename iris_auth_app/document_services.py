from datetime import timedelta
from statistics import median
from urllib.parse import urlencode

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, F
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.http import content_disposition_header
from django.views.decorators.http import require_http_methods
from django.views.decorators.cache import never_cache
from django.views.decorators.vary import vary_on_headers

from .models import DocumentRequest, IrisUser


Status = DocumentRequest.Status
Kind = DocumentRequest.Kind
LOAN_BUNDLE = 'loan_bundle'
MAX_PDF_BYTES = 10 * 1024 * 1024
REPORT_PERIODS = (7, 30, 90)
AGE_BANDS = (
    ('0-2', '0–2 days', 0, 3),
    ('3-7', '3–7 days', 3, 8),
    ('8-plus', '8+ days', 8, None),
)


class RequestForm(forms.Form):
    kind = forms.ChoiceField(label='Document', choices=[
        ('College documents', [choice for choice in Kind.choices if not choice[0].startswith('hostel_')]),
        ('Hostel documents', [choice for choice in Kind.choices if choice[0].startswith('hostel_')]),
        ('Education loan package', [(LOAN_BUNDLE, 'Loan bonafide letter and hostel fee statement')]),
    ])
    purpose = forms.CharField(max_length=240)
    institution = forms.CharField(label='Bank or institution (if applicable)', max_length=160, required=False)
    details = forms.CharField(
        label='Additional details', max_length=1500, required=False, widget=forms.Textarea(attrs={'rows': 3}),
        help_text='For hostel requests, include the hostel name, academic year or fee period when relevant.',
    )

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('kind') in (Kind.LOAN, LOAN_BUNDLE) and not cleaned.get('institution'):
            self.add_error('institution', 'Enter the bank or institution for the education loan.')
        return cleaned


class AssignmentForm(forms.Form):
    assignee = forms.ModelChoiceField(
        label='Office staff member',
        queryset=IrisUser.objects.filter(is_staff=True, is_active=True, is_superuser=False).order_by('display_name'),
    )


class ProcessingForm(forms.Form):
    status = forms.ChoiceField(choices=[
        (status, status.label) for status in (Status.PROCESSING, Status.NEEDS_INFO, Status.READY, Status.DECLINED)
    ])
    note = forms.CharField(label='Message to student', max_length=1000, required=False,
                           widget=forms.Textarea(attrs={'rows': 3}))
    document = forms.FileField(
        label='Issued PDF', required=False, widget=forms.ClearableFileInput(attrs={'accept': 'application/pdf,.pdf'}),
    )

    def clean_document(self):
        document = self.cleaned_data['document']
        if document:
            if document.size > MAX_PDF_BYTES:
                raise forms.ValidationError('Upload a PDF up to 10 MB.')
            if not document.name.lower().endswith('.pdf') or document.read(5) != b'%PDF-':
                raise forms.ValidationError('Upload a PDF file.')
            document.seek(0)
        return document

    def clean(self):
        cleaned = super().clean()
        status, note, document = (cleaned.get(key) for key in ('status', 'note', 'document'))
        if status in (Status.NEEDS_INFO, Status.DECLINED) and not note:
            self.add_error('note', 'Tell the student what is missing or why the request was declined.')
        if status == Status.READY and not (note or document):
            self.add_error('note', 'Upload the issued PDF or provide pickup instructions.')
        if document and status != Status.READY:
            self.add_error('document', 'Select Ready when attaching the issued document.')
        return cleaned


class ReplyForm(forms.Form):
    note = forms.CharField(label='Reply to the office', max_length=1000, widget=forms.Textarea(attrs={'rows': 3}))


def _record_change(item, status, note=''):
    item.status = status
    item.history = [*item.history, {'status': status.label, 'note': note, 'at': timezone.now().isoformat()}]


def _visible_to(user):
    records = DocumentRequest.objects.select_related('student', 'assignee')
    if user.is_superuser:
        return records
    if user.is_staff:
        return records.filter(assignee=user)
    return records.filter(student=user)


def _received_in_period(records, now, days):
    return records.filter(created_at__range=(now - timedelta(days=days), now))


def _open_requests(records, now):
    return records.filter(created_at__lte=now).exclude(status__in=(Status.READY, Status.DECLINED))


def _age_band(records, now, first_day, next_band_day):
    records = records.filter(created_at__lte=now - timedelta(days=first_day))
    if next_band_day is not None:
        records = records.filter(created_at__gt=now - timedelta(days=next_band_day))
    return records


def _queue_link(**filters):
    return reverse('office_documents') + '?' + urlencode(filters)


@login_required(login_url='login')
@require_http_methods(['GET', 'POST'])
def student_documents(request):
    if request.user.is_staff or request.user.is_superuser:
        raise PermissionDenied
    form = RequestForm(request.POST if request.method == 'POST' else None)
    if form.is_valid():
        values = form.cleaned_data.copy()
        kind = values.pop('kind')
        kinds = (Kind.LOAN, Kind.HOSTEL_FEE) if kind == LOAN_BUNDLE else (kind,)
        with transaction.atomic():
            for kind in kinds:
                item = DocumentRequest(student=request.user, kind=kind, **values)
                _record_change(item, Status.SUBMITTED)
                item.save()
        messages.success(request, 'Two requests were submitted for your loan.' if len(kinds) == 2 else 'Request submitted.')
        return redirect('student_documents')
    return render(request, 'iris_auth_app/documents/student.html', {
        'form': form, 'items': _visible_to(request.user).defer('file_data', 'history'),
    })


@login_required(login_url='staff_login')
@require_http_methods(['GET'])
def office_documents(request):
    if not request.user.is_staff:
        raise PermissionDenied
    records = _visible_to(request.user).defer('file_data', 'history')
    unassigned = request.user.is_superuser and request.GET.get('queue') == 'unassigned'
    if unassigned:
        records = records.filter(assignee__isnull=True).exclude(status__in=(Status.READY, Status.DECLINED))
    now = timezone.now()
    status = request.GET.get('status')
    selected_days = request.GET.get('days')
    selected_age = request.GET.get('age')
    applied_filter = ''
    for value, label, first_day, next_band_day in AGE_BANDS:
        if selected_age == value:
            records = _age_band(_open_requests(records, now), now, first_day, next_band_day).order_by('created_at', 'pk')
            applied_filter = f'Open requests waiting {label}'
            break
    if not applied_filter and status in Status.values:
        records = records.filter(status=status)
        applied_filter = f'{Status(status).label} requests'
        if selected_days in {str(days) for days in REPORT_PERIODS}:
            records = _received_in_period(records, now, int(selected_days))
            applied_filter += f' received in the last {selected_days} days'
    return render(request, 'iris_auth_app/documents/office.html', {
        'items': records, 'unassigned': unassigned, 'applied_filter': applied_filter,
    })


def _ready_timestamp(history):
    for event in reversed(history):
        if event.get('status') == Status.READY.label:
            try:
                timestamp = parse_datetime(event.get('at', ''))
            except (TypeError, ValueError):
                return None
            if timestamp and timezone.is_aware(timestamp):
                return timestamp
            return None
    return None


@login_required(login_url='staff_login')
@require_http_methods(['GET'])
@never_cache
@vary_on_headers('HX-Request')
def office_document_report(request):
    if not request.user.is_staff:
        raise PermissionDenied

    selected = request.GET.get('days', '30')
    days = int(selected) if selected in {str(period) for period in REPORT_PERIODS} else 30
    now = timezone.now()
    records = _visible_to(request.user)
    cohort = _received_in_period(records, now, days)
    counts = dict(cohort.order_by().values('status').annotate(total=Count('pk')).values_list('status', 'total'))
    status_rows = [(label, counts.get(value, 0)) for value, label in Status.choices]

    durations = []
    for created_at, history in cohort.filter(status=Status.READY).values_list('created_at', 'history').iterator():
        ready_at = _ready_timestamp(history)
        if ready_at and created_at <= ready_at <= now:
            durations.append((ready_at - created_at).total_seconds() / 3600)

    open_records = _open_requests(records, now)
    age_rows = [
        (label, _age_band(open_records, now, first_day, next_band_day).count())
        for _, label, first_day, next_band_day in AGE_BANDS
    ]

    template = ('iris_auth_app/documents/report_data.html' if request.headers.get('HX-Request') == 'true'
                else 'iris_auth_app/documents/report.html')
    return render(request, template, {
        'periods': REPORT_PERIODS, 'days': days, 'age_rows': age_rows,
        'status_drilldowns': [(label, count, _queue_link(status=value, days=days))
                              for (value, _), (label, count) in zip(Status.choices, status_rows)],
        'age_drilldowns': [(label, count, _queue_link(age=value))
                           for (value, *_), (label, count) in zip(AGE_BANDS, age_rows)],
        'received': sum(counts.values()), 'open_count': sum(count for _, count in age_rows),
        'ready': counts.get(Status.READY, 0),
        'median_hours': median(durations) if durations else None,
        'timed_requests': len(durations),
        'chart_data': {'status': status_rows, 'age': age_rows},
    })


@login_required(login_url='login')
@require_http_methods(['GET', 'POST'])
def document_detail(request, pk):
    records = _visible_to(request.user).defer('file_data')
    bound = request.POST if request.method == 'POST' else None
    with transaction.atomic():
        if bound is not None:
            # Lock before checking the current status and assignment.
            if not records.filter(pk=pk).update(status=F('status')):
                raise Http404
        item = get_object_or_404(records, pk=pk)
        closed = item.status in (Status.READY, Status.DECLINED)
        form = None
        if request.user.is_superuser and not closed:
            form = AssignmentForm(bound, initial={'assignee': item.assignee_id})
        elif request.user.is_staff and item.status in (Status.ASSIGNED, Status.PROCESSING):
            form = ProcessingForm(bound, request.FILES if bound is not None else None)
        elif not request.user.is_staff and item.status == Status.NEEDS_INFO:
            form = ReplyForm(bound)
        if bound is not None and form is None:
            raise PermissionDenied
        if form is not None and form.is_valid():
            data = form.cleaned_data
            if isinstance(form, AssignmentForm):
                if item.assignee_id != data['assignee'].pk:
                    item.assignee = data['assignee']
                    next_status = Status.NEEDS_INFO if item.status == Status.NEEDS_INFO else Status.ASSIGNED
                    _record_change(item, next_status, f'Assigned to {item.assignee.display_name}.')
                    item.save(update_fields=['assignee', 'status', 'history'])
            elif isinstance(form, ProcessingForm):
                next_status = Status(data['status'])
                _record_change(item, next_status, data['note'])
                item.delivery_note = data['note'] if next_status == Status.READY else ''
                update_fields = ['status', 'history', 'delivery_note']
                if data['document']:
                    item.filename = data['document'].name
                    item.file_data = data['document'].read(MAX_PDF_BYTES)
                    update_fields.extend(['filename', 'file_data'])
                item.save(update_fields=update_fields)
            else:
                _record_change(item, Status.PROCESSING, f'Student reply: {data["note"]}')
                item.save(update_fields=['status', 'history'])
            messages.success(request, 'Request updated.')
            return redirect('document_detail', pk=item.pk)
    return render(request, 'iris_auth_app/documents/detail.html', {'item': item, 'form': form})


@login_required(login_url='login')
@require_http_methods(['GET'])
def document_download(request, pk):
    item = get_object_or_404(_visible_to(request.user).filter(status=Status.READY).exclude(filename=''), pk=pk)
    return HttpResponse(item.file_data, content_type='application/pdf', headers={
        'Content-Disposition': content_disposition_header(True, item.filename),
        'Cache-Control': 'private, no-store',
        'X-Content-Type-Options': 'nosniff',
    })
