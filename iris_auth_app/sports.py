from datetime import datetime, time, timedelta, timezone

from django import forms
from django.db import transaction
from django.db.models import Count, Exists, F, OuterRef
from django.utils import timezone as django_timezone

from .models import SportsMatch, SportsRegistration, SportsTrial


CAMPUS_TIMEZONE = timezone(timedelta(hours=5, minutes=30))


class SportsTrialForm(forms.ModelForm):
    class Meta:
        model = SportsTrial
        fields = ('sport', 'venue', 'date', 'starts_at', 'ends_at', 'signup_deadline',
                  'capacity', 'beginners_welcome', 'eligibility')
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
            'signup_deadline': forms.DateInput(attrs={'type': 'date'}),
            'starts_at': forms.TimeInput(attrs={'type': 'time'}),
            'ends_at': forms.TimeInput(attrs={'type': 'time'}),
        }

    def clean(self):
        cleaned = super().clean()
        day, start, deadline = (cleaned.get(field) for field in ('date', 'starts_at', 'signup_deadline'))
        now = campus_now()
        if day and start and datetime.combine(day, start, CAMPUS_TIMEZONE) <= now:
            self.add_error('date', 'Choose a trial start in the future.')
        if deadline and deadline < now.date():
            self.add_error('signup_deadline', 'Choose today or a future date.')
        return cleaned


def campus_now():
    return django_timezone.localtime(timezone=CAMPUS_TIMEZONE)


class SportsFixtureForm(forms.ModelForm):
    class Meta:
        model = SportsMatch
        fields = ('sport', 'event', 'team_one', 'team_two', 'venue', 'date', 'starts_at', 'is_final')
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
            'starts_at': forms.TimeInput(attrs={'type': 'time'}),
        }

    def clean(self):
        cleaned = super().clean()
        day, start = cleaned.get('date'), cleaned.get('starts_at')
        if day and start and datetime.combine(day, start, CAMPUS_TIMEZONE) <= campus_now():
            self.add_error('date', 'Choose a match start in the future.')
        return cleaned


class SportsResultForm(forms.ModelForm):
    class Meta:
        model = SportsMatch
        fields = ('outcome', 'score')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        choices = [(SportsMatch.Outcome.HOME, self.instance.team_one), (SportsMatch.Outcome.AWAY, self.instance.team_two)]
        if not self.instance.is_final:
            choices.append((SportsMatch.Outcome.DRAW, 'Draw'))
        self.fields['outcome'].choices = choices
        self.fields['outcome'].required = True

    def clean(self):
        cleaned = super().clean()
        if trial_start(self.instance) > campus_now():
            raise forms.ValidationError('Publish the result after the match has started.')
        return cleaned


def trial_start(trial):
    return datetime.combine(trial.date, trial.starts_at, CAMPUS_TIMEZONE)


def trial_cards(student, timetable):
    now = campus_now()
    registrations = SportsRegistration.objects.filter(trial=OuterRef('pk'), student=student)
    trials = SportsTrial.objects.filter(date__gte=now.date()).annotate(
        registered=Exists(registrations), reserved=Count('registrations'),
    )
    for trial in trials:
        if trial_start(trial) <= now and not trial.registered:
            continue
        yield {
            'trial': trial,
            'conflicts': timetable_conflicts(trial, timetable),
            'spots': max(0, trial.capacity - trial.reserved),
            'closed': now.date() > trial.signup_deadline or trial_start(trial) <= now,
            'can_cancel': trial_start(trial) > now,
        }


def timetable_conflicts(trial, timetable):
    rows = timetable['sections'][0]['rows']
    weekday = trial.date.weekday()
    if weekday >= len(rows):
        return []
    conflicts = []
    for slot, cell in zip(timetable['slots'], rows[weekday]['cells']):
        if slot.get('is_lunch') or cell.get('is_lunch'):
            continue
        start, end = (time.fromisoformat(value) for value in slot['time'].split(' - '))
        # The timetable labels afternoon slots as 01:45 through 04:20.
        start, end = (value.replace(hour=value.hour + 12) if value.hour < 8 else value for value in (start, end))
        if trial.starts_at < end and trial.ends_at > start:
            conflicts.append({'subject': cell['text'], 'start': start, 'end': end})
    return conflicts


@transaction.atomic
def change_registration(trial_id, student, action):
    # Acquire the database write lock before reading capacity, including on SQLite.
    if not SportsTrial.objects.filter(pk=trial_id).update(capacity=F('capacity')):
        raise SportsTrial.DoesNotExist
    trial = SportsTrial.objects.get(pk=trial_id)
    now = campus_now()
    signup = trial.registrations.filter(student=student)
    if trial_start(trial) <= now:
        return 'This trial has already started.', False
    if action == 'cancel':
        signup.delete()
        return 'Your registration was cancelled.', True
    if signup.exists():
        return 'Your place is already confirmed.', True
    if now.date() > trial.signup_deadline:
        return 'Registration has closed for this trial.', False
    if trial.registrations.count() >= trial.capacity:
        return 'This trial is full.', False
    trial.registrations.create(student=student)
    return 'Your place is confirmed.', True
