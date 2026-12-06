from datetime import date
from pathlib import Path

from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .models import AttendanceEntry, IrisUser, OnDutyRequest


class OnDutyTests(TestCase):
    def setUp(self):
        self.student = IrisUser.objects.create_user(username='duty-student')
        self.staff = IrisUser.objects.create_user(username='attendance-staff', is_staff=True)
        self.mentor = IrisUser.objects.create_user(username='duty-mentor', is_staff=True)
        self.mentor.user_permissions.add(Permission.objects.get(codename='review_ondutyrequest'))
        self.entry = AttendanceEntry.objects.create(
            student=self.student, class_name='CSE A', subject='Theory of Computation',
            date=date(2026, 12, 7), status=AttendanceEntry.STATUS_ABSENT,
        )

    def submit(self):
        self.client.force_login(self.student)
        photo = Path(__file__).resolve().parent.parent / 'synthetic_eye.png'
        return self.client.post(reverse('student_on_duty'), {
            'date': self.entry.date.isoformat(), 'subject': self.entry.subject,
            'reason': 'Representing the college at a sports event.',
            'photo': SimpleUploadedFile('permission.png', photo.read_bytes(), content_type='image/png'),
        })

    def submit_all_periods(self, start='2026-12-07', end='2026-12-08'):
        self.client.force_login(self.student)
        photo = Path(__file__).resolve().parent.parent / 'synthetic_eye.png'
        return self.client.post(reverse('student_on_duty'), {
            'date': start, 'end_date': end, 'subject': '__all_periods__',
            'reason': 'Attending a two-day workshop.',
            'photo': SimpleUploadedFile('permission.png', photo.read_bytes(), content_type='image/png'),
        })

    def test_one_approval_protects_all_subjects_across_two_days(self):
        self.assertRedirects(self.submit_all_periods(), reverse('student_on_duty'))
        application = OnDutyRequest.objects.get()
        self.assertEqual(application.end_date, date(2026, 12, 8))
        self.assertContains(self.submit_all_periods('2026-12-08', '2026-12-09'), 'already covers this selection')
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.status, AttendanceEntry.STATUS_ABSENT)

        self.client.force_login(self.mentor)
        queue = self.client.get(reverse('mentor_on_duty'))
        self.assertContains(queue, 'All periods')
        self.assertContains(queue, '7 Dec 2026 – 8 Dec 2026')
        self.assertEqual(self.client.get(reverse('on_duty_photo', args=[application.pk])).status_code, 200)
        self.client.post(reverse('mentor_on_duty'), {'application': application.pk, 'decision': 'approved'})
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.status, AttendanceEntry.STATUS_ON_DUTY)

        self.client.force_login(self.staff)
        staff_url = reverse('staff_attendance')
        for day, expected_status in [('2026-12-08', 'on_duty'), ('2026-12-09', 'absent')]:
            with self.subTest(day=day):
                selection = {'class_name': self.entry.class_name, 'subject': 'Networks', 'date': day}
                if expected_status == 'on_duty':
                    self.assertContains(self.client.get(staff_url, selection), 'Mentor approved')
                self.assertEqual(self.client.post(staff_url, {**selection, f'status_{self.student.pk}': 'absent'}).status_code, 302)
                self.assertEqual(
                    AttendanceEntry.objects.get(student=self.student, subject='Networks', date=day).status,
                    expected_status,
                )

    def test_all_periods_validates_date_order_and_supports_one_day(self):
        self.assertContains(
            self.submit_all_periods('2026-12-08', '2026-12-07'),
            'The end date must be on or after the start date.',
        )
        self.assertFalse(OnDutyRequest.objects.exists())
        self.assertRedirects(self.submit_all_periods(end=''), reverse('student_on_duty'))
        request = OnDutyRequest.objects.get()
        self.assertEqual(request.date, request.end_date)

    def test_mentor_approval_locks_the_absence_and_credits_attendance(self):
        self.assertRedirects(self.submit(), reverse('student_on_duty'))
        application = OnDutyRequest.objects.get()
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.status, AttendanceEntry.STATUS_ABSENT)
        self.client.force_login(self.mentor)
        self.client.post(reverse('mentor_on_duty'), {'application': application.pk, 'decision': 'approved'})
        application.refresh_from_db()
        self.assertEqual(application.reviewer, self.mentor)

        self.client.force_login(self.staff)
        self.assertContains(self.client.get(reverse('staff_dashboard')), 'Only assigned mentors can review requests')
        staff_url = reverse('staff_attendance')
        selection = {'class_name': self.entry.class_name, 'subject': self.entry.subject, 'date': self.entry.date.isoformat()}
        self.assertContains(self.client.get(staff_url, selection), 'Mentor approved')
        self.client.post(staff_url, {**selection, f'status_{self.student.pk}': 'absent'})
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.status, AttendanceEntry.STATUS_ON_DUTY)

        self.client.force_login(self.student)
        response = self.client.get(reverse('student_attendance'), {
            'subject': self.entry.subject, 'target': 75, 'upcoming': 1, 'missed': 0,
        })
        self.assertContains(response, '1 of 1 classes attended')

    def test_private_photo_and_mentor_only_review(self):
        self.submit()
        application = OnDutyRequest.objects.get()
        photo_url = reverse('on_duty_photo', args=[application.pk])
        self.assertEqual(self.client.get(photo_url)['Cache-Control'], 'private, no-store')
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(photo_url).status_code, 404)
        self.assertEqual(self.client.post(reverse('mentor_on_duty'), {
            'application': application.pk, 'decision': 'approved',
        }).status_code, 403)
        self.client.force_login(self.mentor)
        self.assertEqual(self.client.get(photo_url)['Content-Type'], 'image/jpeg')
        self.assertContains(self.client.get(reverse('staff_dashboard')), '1 request waiting for review.')
        self.client.post(reverse('mentor_on_duty'), {'application': application.pk, 'decision': 'rejected'})
        history = self.client.get(reverse('mentor_on_duty'), {'status': 'rejected'})
        self.assertContains(history, 'Rejected (1)')
        self.assertContains(history, 'Reviewed')
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.status, AttendanceEntry.STATUS_ABSENT)
        self.assertRedirects(self.submit(), reverse('student_on_duty'))
