from django import forms

from .models import AttendanceEntry


def build_planner_records(student, attendance_rows):
    """Prefer staff records over the portal's sample totals for each subject."""
    records = {row['subject']: dict(row, is_demo=True) for row in attendance_rows}
    staff_records = {}
    entries = student.attendance_entries.exclude(class_name='').values_list('subject', 'status')
    for subject, status in entries:
        record = staff_records.setdefault(subject, {
            'subject': subject, 'total': 0, 'attended': 0, 'is_demo': False,
        })
        record['total'] += 1
        record['attended'] += status in AttendanceEntry.CREDITED_STATUSES
    records.update(staff_records)
    return [records[subject] for subject in sorted(records)]


class AttendancePlannerForm(forms.Form):
    subject = forms.ChoiceField()
    target = forms.IntegerField(label='Target attendance (%)', min_value=1, max_value=100, initial=75)
    upcoming = forms.IntegerField(label='Upcoming classes in this scenario', min_value=1, initial=10)
    missed = forms.IntegerField(label='Classes you might miss', min_value=0, initial=1)

    def __init__(self, records, data=None):
        super().__init__(data)
        self.records = {record['subject']: record for record in records}
        self.fields['subject'].choices = [(subject, subject) for subject in self.records]
        self.initial['subject'] = next(iter(self.records), '')

    def clean(self):
        cleaned = super().clean()
        upcoming = cleaned.get('upcoming')
        missed = cleaned.get('missed')
        if upcoming is not None and missed is not None and missed > upcoming:
            self.add_error('missed', 'Enter a number no greater than the upcoming classes.')
        return cleaned

    def projection(self):
        record = self.records[self.cleaned_data['subject']]
        target = self.cleaned_data['target']
        upcoming = self.cleaned_data['upcoming']
        missed = self.cleaned_data['missed']
        attended = record['attended']
        total = record['total']
        deficit = target * total - 100 * attended
        projected_total = total + upcoming
        projected_attended = attended + upcoming - missed
        needed_in_window = max(0, (target * projected_total + 99) // 100 - attended)

        streak = None
        if deficit <= 0:
            streak = 0
        elif target < 100:
            improvement_per_class = 100 - target
            streak = (deficit + improvement_per_class - 1) // improvement_per_class

        return {
            'record': record,
            'target': target,
            'streak': streak,
            'projected': 100 * projected_attended / projected_total,
            'perfect': 100 * (attended + upcoming) / projected_total,
            'hits_target': 100 * projected_attended >= target * projected_total,
            'can_reach': needed_in_window <= upcoming,
            'can_miss': upcoming - needed_in_window,
        }
