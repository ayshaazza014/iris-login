import csv
import io
from datetime import datetime

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, F
from django.db.models.functions import Lower
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from .models import ExamSeat, ExamSession, IrisUser
from .sports import CAMPUS_TIMEZONE, campus_now


class ExamForm(forms.ModelForm):
    class Meta:
        model = ExamSession
        fields = ('subject_code', 'subject', 'date', 'reports_at', 'starts_at', 'instructions')
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
            'reports_at': forms.TimeInput(attrs={'type': 'time'}),
            'starts_at': forms.TimeInput(attrs={'type': 'time'}),
            'instructions': forms.Textarea(attrs={'rows': 3}),
        }

    def clean(self):
        values = super().clean()
        day, start = values.get('date'), values.get('starts_at')
        if day and start and datetime.combine(day, start, CAMPUS_TIMEZONE) <= campus_now():
            self.add_error('date', 'Choose an upcoming examination time.')
        return values


class SeatingForm(forms.Form):
    csv_text = forms.CharField(
        label='Paste seating CSV',
        required=False,
        widget=forms.Textarea(attrs={'rows': 5, 'spellcheck': 'false', 'placeholder': 'usn,room,seat'}),
    )
    upload = forms.FileField(
        label='Or upload a CSV file',
        required=False,
        widget=forms.ClearableFileInput(attrs={'accept': '.csv,text/csv'}),
    )

    def clean(self):
        values = super().clean()
        upload, text = values.get('upload'), values.get('csv_text')
        if bool(upload) == bool(text):
            raise forms.ValidationError('Paste the seating CSV or choose a file. Use one option at a time.')
        size = upload.size if upload else len(text.encode('utf-8'))
        if size > 512 * 1024:
            raise forms.ValidationError('The seating CSV must be 512 KB or smaller.')
        try:
            text = upload.read().decode('utf-8-sig') if upload else text.lstrip('\ufeff')
            rows = csv.DictReader(io.StringIO(text, newline=''), strict=True)
            if rows.fieldnames != ['usn', 'room', 'seat']:
                raise forms.ValidationError('Use the header usn,room,seat in that order.')
            numbers, chairs, allocations = set(), set(), []
            for row in rows:
                if len(row) != 3 or any(value is None for value in row.values()):
                    raise forms.ValidationError(f'Row {rows.line_num} must contain exactly three columns.')
                usn, room, seat = (row[key].strip() for key in ('usn', 'room', 'seat'))
                if not usn and not room and not seat:
                    continue
                if not all((usn, room, seat)) or len(usn) > 64 or len(room) > 140 or len(seat) > 30:
                    raise forms.ValidationError(f'Row {rows.line_num} has a missing or invalid USN, room, or seat.')
                usn_key = usn.lower()
                chair = (room.casefold(), seat.casefold())
                if usn_key in numbers:
                    raise forms.ValidationError(f'Row {rows.line_num}: this USN appears more than once.')
                if chair in chairs:
                    raise forms.ValidationError(f'Row {rows.line_num}: this room and seat are already assigned.')
                numbers.add(usn_key)
                chairs.add(chair)
                allocations.append((rows.line_num, usn_key, room, seat))
                if len(allocations) > 5000:
                    raise forms.ValidationError('The CSV can contain up to 5,000 seat allocations.')
        except (UnicodeDecodeError, csv.Error) as exc:
            raise forms.ValidationError('Use valid UTF-8 CSV text.') from exc
        if not allocations:
            raise forms.ValidationError('Add at least one student allocation.')
        values['allocations'] = allocations
        return values


def _require_exam_office(user):
    if not (user.is_staff and user.has_perm('iris_auth_app.manage_exam_seating')):
        raise PermissionDenied


def published_student_seats(student):
    return student.exam_seats.filter(exam__published_at__isnull=False).select_related('exam').order_by(
        'exam__date', 'exam__starts_at', 'exam_id',
    )


@login_required(login_url='login')
@require_http_methods(['GET'])
def student_examinations(request):
    if request.user.is_staff or request.user.is_superuser:
        raise PermissionDenied
    today = campus_now().date()
    return render(request, 'iris_auth_app/examinations/student.html', {
        'upcoming': published_student_seats(request.user).filter(exam__date__gte=today),
    })


@login_required(login_url='staff_login')
@require_http_methods(['GET', 'POST'])
def staff_exam_schedule(request):
    if not request.user.is_staff:
        raise PermissionDenied
    form = ExamForm(request.POST if request.method == 'POST' else None)
    if form.is_valid():
        form.save()
        messages.success(request, 'Exam scheduled as a draft. The Exam Office can add and publish the seating plan.')
        return redirect('staff_exam_schedule')
    return render(request, 'iris_auth_app/examinations/staff_schedule.html', {
        'form': form,
        'exams': ExamSession.objects.filter(date__gte=campus_now().date()),
    })


@login_required(login_url='staff_login')
@require_http_methods(['GET', 'POST'])
def exam_office(request):
    _require_exam_office(request.user)
    form = ExamForm(request.POST if request.method == 'POST' else None)
    if form.is_valid():
        exam = form.save()
        messages.success(request, 'Draft exam created. Upload its seating plan next.')
        return redirect('exam_office_seating', pk=exam.pk)
    return render(request, 'iris_auth_app/examinations/office.html', {
        'form': form, 'exams': ExamSession.objects.annotate(seat_count=Count('seats')),
    })


def _replace_seating(exam, allocations):
    numbers = {number for _, number, _, _ in allocations}
    students = {}
    rows = IrisUser.objects.filter(is_active=True, is_staff=False, is_superuser=False).annotate(
        usn_key=Lower('student_id'),
    ).filter(usn_key__in=numbers).values_list('usn_key', 'pk')
    for usn, pk in rows:
        students.setdefault(usn, []).append(pk)
    previous = {seat.student_id: seat for seat in exam.seats.all()}
    now = campus_now()
    updated = []
    for row, usn, room, chair in allocations:
        matches = students.get(usn, [])
        if not matches:
            raise forms.ValidationError(f'Row {row}: unknown or inactive student USN.')
        if len(matches) != 1:
            raise forms.ValidationError(f'Row {row}: that USN is linked to multiple accounts.')
        student_id = matches[0]
        old = previous.get(student_id)
        changed_at = old.room_changed_at if old else None
        if exam.published_at and old and old.room.casefold() != room.casefold():
            changed_at = now
        updated.append(ExamSeat(exam=exam, student_id=student_id, room=room, seat=chair, room_changed_at=changed_at))
    if exam.published_at and {seat.student_id for seat in updated} != previous.keys():
        raise forms.ValidationError('A revision must keep the published student list. Update the rooms or seats for those students.')
    exam.seats.all().delete()
    ExamSeat.objects.bulk_create(updated)


@login_required(login_url='staff_login')
@require_http_methods(['GET', 'POST'])
def exam_office_seating(request, pk):
    _require_exam_office(request.user)
    form = SeatingForm()
    exams = ExamSession.objects.filter(pk=pk)
    if request.method == 'POST':
        action = request.POST.get('action')
        if action not in ('upload', 'publish'):
            return HttpResponseBadRequest('Choose upload or publish.')
        if action == 'upload':
            form = SeatingForm(request.POST, request.FILES)
        with transaction.atomic():
            if not exams.update(published_at=F('published_at')):
                raise Http404
            exam = exams.get()
            now = campus_now()
            if datetime.combine(exam.date, exam.starts_at, CAMPUS_TIMEZONE) <= now:
                messages.error(request, 'This exam has started. Seating cannot be changed.')
            elif action == 'publish':
                if exam.published_at:
                    messages.info(request, 'The seating plan is already published.')
                elif not exam.seats.exists():
                    messages.error(request, 'Upload a seating plan before publishing.')
                else:
                    exam.published_at = now
                    exam.save(update_fields=['published_at'])
                    messages.success(request, 'Seating published. Students can see their room and seat.')
                return redirect('exam_office_seating', pk=pk)
            elif form.is_valid():
                try:
                    _replace_seating(exam, form.cleaned_data['allocations'])
                except forms.ValidationError as exc:
                    form.add_error(None, exc)
                else:
                    messages.success(request, 'Revised seating is now visible to students.' if exam.published_at else 'Seating saved as a draft.')
                    return redirect('exam_office_seating', pk=pk)
    exam = get_object_or_404(exams)
    return render(request, 'iris_auth_app/examinations/seating.html', {
        'exam': exam, 'form': form, 'seats': exam.seats.select_related('student').order_by('room', 'seat'),
    })
