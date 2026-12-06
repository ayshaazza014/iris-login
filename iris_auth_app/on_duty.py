from django import forms
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from .models import AttendanceEntry, IrisUser, OnDutyRequest


class OnDutyForm(forms.Form):
    ALL_PERIODS = '__all_periods__'
    subject = forms.ChoiceField(label='Periods covered')
    date = forms.DateField(label='Start date', widget=forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}))
    end_date = forms.DateField(
        label='End date', required=False,
        widget=forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
        help_text='For all periods only. Leave blank for one day.',
    )
    reason = forms.CharField(max_length=500, widget=forms.Textarea(attrs={'rows': 3}))
    photo = forms.FileField(
        label='Permission photo',
        widget=forms.ClearableFileInput(attrs={'accept': 'image/jpeg,image/png'}),
    )

    def __init__(self, subjects, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['subject'].choices = [
            ('', 'Select all periods or a subject'), (self.ALL_PERIODS, 'All periods'),
            *((subject, subject) for subject in subjects if subject != self.ALL_PERIODS),
        ]

    def clean(self):
        values = super().clean()
        start, end = values.get('date'), values.get('end_date')
        if values.get('subject') == self.ALL_PERIODS:
            if start and end and end < start:
                self.add_error('end_date', 'The end date must be on or after the start date.')
            values['subject'] = ''
            values['end_date'] = end or start
        elif end:
            self.add_error('end_date', 'Choose All periods to request a date range.')
        return values


def lock_students(student_ids):
    # Acquire a write lock before checking approval, including on SQLite.
    IrisUser.objects.filter(pk__in=student_ids).update(is_active=F('is_active'))


@transaction.atomic
def submit_request(student, *, subject, date, end_date, reason, photo):
    lock_students([student.pk])
    active = student.on_duty_requests.filter(
        status__in=(OnDutyRequest.Status.PENDING, OnDutyRequest.Status.APPROVED),
    )
    if end_date:
        overlaps = active.filter(date__lte=end_date, end_date__gte=date)
    else:
        overlaps = active.filter(
            Q(subject__iexact=subject, date=date, end_date__isnull=True)
            | Q(date__lte=date, end_date__gte=date),
        )
    if overlaps.exists():
        return False
    OnDutyRequest.objects.create(
        student=student, subject=subject, date=date, end_date=end_date, reason=reason, photo=photo,
    )
    return True


def approved_on_duty_ids(subject, date, roster):
    return set(OnDutyRequest.objects.filter(
        Q(subject__iexact=subject, date=date, end_date__isnull=True)
        | Q(date__lte=date, end_date__gte=date),
        student__in=roster,
        status=OnDutyRequest.Status.APPROVED,
    ).values_list('student_id', flat=True))


@transaction.atomic
def review_request(application, reviewer, decision):
    lock_students([application.student_id])
    updated = OnDutyRequest.objects.filter(pk=application.pk, status=OnDutyRequest.Status.PENDING).update(
        status=decision, reviewer=reviewer, reviewed_at=timezone.now(),
    )
    if updated and decision == OnDutyRequest.Status.APPROVED:
        entries = AttendanceEntry.objects.filter(student_id=application.student_id)
        if application.end_date:
            entries = entries.filter(date__range=(application.date, application.end_date))
        else:
            entries = entries.filter(subject__iexact=application.subject, date=application.date)
        entries.update(status=AttendanceEntry.STATUS_ON_DUTY)
    return bool(updated)
