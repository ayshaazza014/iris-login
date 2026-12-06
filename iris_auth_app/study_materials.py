from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from .models import StudyResource


MAX_UPLOAD_BYTES = 20 * 1024 * 1024


class StudyResourceForm(forms.ModelForm):
    upload = forms.FileField(required=False, label='File')

    class Meta:
        model = StudyResource
        fields = ('department', 'semester', 'subject', 'title', 'url', 'upload')
        labels = {'url': 'External link'}

    def clean(self):
        cleaned = super().clean()
        url, upload = cleaned.get('url'), cleaned.get('upload')
        if url and not url.lower().startswith('https://'):
            self.add_error('url', 'Enter an HTTPS link.')
        if upload and upload.size > MAX_UPLOAD_BYTES:
            self.add_error('upload', 'Upload a file no larger than 20 MB.')
        if not url and not upload and not self.errors:
            raise forms.ValidationError('Add an external link or choose a file.')
        return cleaned


@login_required(login_url='staff_login')
@require_http_methods(['GET', 'POST'])
def staff_study_materials(request):
    if not request.user.is_staff:
        raise PermissionDenied
    form = StudyResourceForm(
        request.POST if request.method == 'POST' else None,
        request.FILES if request.method == 'POST' else None,
    )
    if form.is_valid():
        resource = form.save(commit=False)
        upload = form.cleaned_data.get('upload')
        if upload:
            resource.filename = upload.name
            resource.file_data = upload.read(MAX_UPLOAD_BYTES + 1)
        resource.save()
        messages.success(request, 'Study material published.')
        return redirect('staff_study_materials')
    return render(request, 'iris_auth_app/staff_study_materials.html', {
        'form': form, 'resources': StudyResource.objects.defer('file_data').order_by('-created_at'),
    })
