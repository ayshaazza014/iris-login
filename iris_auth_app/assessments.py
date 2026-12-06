from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from .models import Assessment, IrisUser
from .sports import campus_now


class StudentChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, student):
        return f'{student.display_name} · {student.student_id or student.username}'


class AssessmentForm(forms.ModelForm):
    student = StudentChoiceField(
        queryset=IrisUser.objects.filter(is_active=True, is_staff=False, is_superuser=False)
        .only('display_name', 'student_id', 'username').order_by('display_name', 'username'),
        empty_label='Select a student',
        error_messages={'required': 'Select the student who should receive this assessment.'},
    )
    due_date = forms.DateField(
        widget=forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
        help_text='Use the calendar to select today or a future date (IST).',
        error_messages={'required': 'Select a due date.'},
    )

    class Meta:
        model = Assessment
        fields = ('student', 'title', 'subject', 'assessment_type', 'due_date', 'description')
        widgets = {'description': forms.Textarea(attrs={'rows': 3})}
        error_messages = {
            'title': {'required': 'Enter an assessment title.'},
            'subject': {'required': 'Enter the subject.'},
            'assessment_type': {'required': 'Select an assessment type.'},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.today = campus_now().date()
        self.fields['due_date'].widget.attrs['min'] = self.today.isoformat()
        self.fields['assessment_type'].choices = [
            ('', 'Select an assessment type'), *Assessment.TYPE_CHOICES,
        ]

    def clean_due_date(self):
        day = self.cleaned_data['due_date']
        if day < self.today:
            raise forms.ValidationError('Choose today or a future due date.')
        return day


@login_required(login_url='staff_login')
@require_http_methods(['GET', 'POST'])
def staff_assessments(request):
    if not request.user.is_staff:
        raise PermissionDenied
    form = AssessmentForm(request.POST if request.method == 'POST' else None)
    if form.is_valid():
        assessment = form.save()
        messages.success(request, 'Assessment scheduled. The student can see it in Assessments.')
        return redirect(f"{reverse('staff_assessments')}#assessment-{assessment.pk}")
    assessments = Assessment.objects.select_related('student').order_by('-pk')
    return render(request, 'iris_auth_app/assessments/staff.html', {
        'form': form,
        'page': Paginator(assessments, 25).get_page(request.GET.get('page')),
    })
