from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .models import IrisUser, StudyResource


class StaffStudyMaterialTests(TestCase):
    def test_staff_can_publish_link_and_document_for_the_matching_cohort(self):
        staff = IrisUser.objects.create_user(username='materials-staff', is_staff=True)
        student = IrisUser.objects.create_user(username='civil-student', department='Civil Engineering', semester='1')
        other = IrisUser.objects.create_user(username='other-semester', department='Civil Engineering', semester='5')
        staff_url = reverse('staff_study_materials')
        self.client.force_login(staff)
        response = self.client.post(staff_url, {
            'department': 'Civil Engineering', 'semester': '1', 'subject': 'Mathematics-I',
            'title': 'Week one lecture notes', 'url': 'https://example.com/notes',
            'upload': SimpleUploadedFile('lecture.docx', b'test document'),
        })
        self.assertRedirects(response, staff_url)
        resource = StudyResource.objects.get()
        download = reverse('download_study_material', args=[resource.pk])

        self.client.force_login(student)
        page = self.client.get(reverse('student_study_materials'))
        self.assertContains(page, 'Civil Engineering Semester 1 notes')
        self.assertNotContains(page, 'Unit 1 Notes')
        self.assertContains(page, 'Week one lecture notes')
        self.assertContains(page, 'https://example.com/notes')
        self.assertContains(page, 'Download lecture.docx')
        attachment = self.client.get(download)
        self.assertEqual(attachment.content, b'test document')
        self.assertIn('attachment', attachment['Content-Disposition'])
        self.assertEqual(self.client.get(staff_url).status_code, 403)

        self.client.force_login(other)
        self.assertNotContains(self.client.get(reverse('student_study_materials')), 'Week one lecture notes')
        self.assertEqual(self.client.get(download).status_code, 404)

    def test_staff_must_supply_a_link_or_file(self):
        staff = IrisUser.objects.create_user(username='resource-staff', is_staff=True)
        self.client.force_login(staff)
        response = self.client.post(reverse('staff_study_materials'), {
            'department': 'Civil Engineering', 'semester': '1', 'subject': 'Mathematics-I', 'title': 'Empty notes',
        })
        self.assertContains(response, 'Add an external link or choose a file.')
        self.assertFalse(StudyResource.objects.exists())
