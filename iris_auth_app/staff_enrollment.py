from django import forms
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.db.models import Q

from .models import IrisUser


class StaffEnrollmentForm(forms.Form):
    username = forms.CharField(label='Staff username', max_length=150, validators=[UnicodeUsernameValidator()])
    display_name = forms.CharField(label='Staff name', max_length=120)
    employee_id = forms.CharField(label='Staff ID (optional)', max_length=64, required=False)
    email = forms.EmailField(label='Email (optional)', max_length=254, required=False)

    def clean(self):
        cleaned = super().clean()
        username = cleaned.get('username')
        employee_id = cleaned.get('employee_id')
        if username and self._identifier_in_use(username):
            self.add_error('username', 'This username is already used as a username or account ID.')
        if employee_id and self._identifier_in_use(employee_id):
            self.add_error('employee_id', 'This staff ID is already used as a username or account ID.')
        return cleaned

    @staticmethod
    def _identifier_in_use(value):
        return IrisUser.objects.filter(Q(username__iexact=value) | Q(student_id__iexact=value)).exists()
