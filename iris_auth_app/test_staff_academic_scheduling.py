from datetime import timedelta

from django.test import TestCase
from django.urls import reverse

from .models import Assessment, ExamSession, IrisUser
from .sports import campus_now


class StaffAcademicSchedulingTests(TestCase):
    def setUp(self):
        self.staff = IrisUser.objects.create_user(username='academic-staff', is_staff=True)
        self.student = IrisUser.objects.create_user(username='academic-student', student_id='ABC101')
        self.other_student = IrisUser.objects.create_user(username='other-academic-student')
        self.assessments = reverse('staff_assessments')
        self.exams = reverse('staff_exam_schedule')
        self.tomorrow = (campus_now().date() + timedelta(days=1)).isoformat()

    def test_staff_can_schedule_an_exam_without_seating_permissions(self):
        self.client.force_login(self.staff)
        dashboard = self.client.get(reverse('staff_dashboard'))
        self.assertContains(dashboard, self.exams)
        self.assertContains(dashboard, self.assessments)
        data = {
            'subject_code': 'BMAT101', 'subject': 'Engineering Mathematics', 'date': self.tomorrow,
            'reports_at': '09:15', 'starts_at': '09:30',
        }
        self.assertEqual(self.client.post(self.exams, {**data, 'reports_at': '10:00'}).status_code, 200)
        self.assertFalse(ExamSession.objects.exists())
        self.assertRedirects(self.client.post(self.exams, data), self.exams)
        exam = ExamSession.objects.get()
        self.assertIsNone(exam.published_at)
        self.assertContains(self.client.get(self.exams), 'Engineering Mathematics')
        self.assertEqual(self.client.get(reverse('exam_office_seating', args=[exam.pk])).status_code, 403)
        self.client.force_login(self.student)
        self.assertNotContains(self.client.get(reverse('student_examinations')), 'Engineering Mathematics')

    def test_assessment_is_visible_only_to_the_selected_student(self):
        self.client.force_login(self.staff)
        data = {
            'student': self.student.pk, 'title': 'Soil report', 'subject': 'Geotechnical Engineering',
            'assessment_type': 'Assignment', 'due_date': self.tomorrow,
        }
        self.assertEqual(self.client.post(self.assessments, {**data, 'student': self.staff.pk}).status_code, 200)
        self.assertFalse(Assessment.objects.exists())
        response = self.client.post(self.assessments, data)
        assessment = Assessment.objects.get()
        self.assertRedirects(response, f'{self.assessments}#assessment-{assessment.pk}')
        self.assertContains(self.client.get(self.assessments), 'Soil report')
        self.client.force_login(self.student)
        self.assertContains(self.client.get(reverse('student_assessments')), 'Soil report')
        self.client.force_login(self.other_student)
        self.assertNotContains(self.client.get(reverse('student_assessments')), 'Soil report')

    def test_assessment_form_explains_missing_fields_and_past_dates(self):
        self.client.force_login(self.staff)
        yesterday = (campus_now().date() - timedelta(days=1)).isoformat()
        response = self.client.post(self.assessments, {
            'title': 'Field journal', 'subject': 'Surveying', 'assessment_type': 'Lab', 'due_date': yesterday,
        })
        self.assertContains(response, 'Assessment was not scheduled.')
        self.assertContains(response, 'Select the student who should receive this assessment.')
        self.assertContains(response, 'Choose today or a future due date.')
        self.assertContains(response, 'value="Field journal"')
        self.assertFalse(Assessment.objects.exists())

    def test_scheduling_requires_staff_access(self):
        for url in (self.exams, self.assessments):
            self.assertRedirects(self.client.get(url), f"{reverse('staff_login')}?next={url}")
        self.client.force_login(self.student)
        for url in (self.exams, self.assessments):
            self.assertEqual(self.client.get(url).status_code, 403)
            self.assertEqual(self.client.post(url, {}).status_code, 403)
