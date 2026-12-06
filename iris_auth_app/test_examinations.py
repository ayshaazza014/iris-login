from datetime import datetime
from unittest.mock import patch

from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .models import ExamSeat, ExamSession, IrisUser
from .sports import CAMPUS_TIMEZONE


class ExaminationTests(TestCase):
    def test_validates_and_publishes_private_seats_and_supports_room_changes(self):
        admin = IrisUser.objects.create_user(username='exam-coordinator', is_staff=True)
        admin.user_permissions.add(Permission.objects.get(codename='manage_exam_seating'))
        ordinary_staff = IrisUser.objects.create_user(username='regular-exam-staff', is_staff=True)
        student = IrisUser.objects.create_user(username='exam-student', student_id='EX101')
        other = IrisUser.objects.create_user(username='another-exam-student', student_id='EX102')
        office = reverse('exam_office')
        student_page = reverse('student_examinations')
        now = datetime(2026, 12, 3, 9, tzinfo=CAMPUS_TIMEZONE)

        def upload(content):
            return self.client.post(seating, {
                'action': 'upload', 'upload': SimpleUploadedFile('seats.csv', content.encode()),
            })

        with patch('iris_auth_app.examinations.campus_now', return_value=now), patch(
            'iris_auth_app.campus_tasks.campus_now', return_value=now,
        ):
            self.client.force_login(ordinary_staff)
            self.assertEqual(self.client.get(office).status_code, 403)
            self.client.force_login(admin)
            created = self.client.post(office, {
                'subject_code': 'BMAT101', 'subject': 'Engineering Mathematics', 'date': '2026-12-10',
                'reports_at': '09:15', 'starts_at': '09:30',
            })
            exam = ExamSession.objects.get()
            seating = reverse('exam_office_seating', args=[exam.pk])
            self.assertRedirects(created, seating)
            self.assertContains(upload('usn,room,seat\nEX101,Hall A,A01\nEX102,hall a,a01\n'), 'already assigned')
            self.assertContains(upload('usn,room,seat\nEX101,Hall A,A01\nex101,Hall B,B09\n'), 'appears more than once')
            self.assertContains(upload('usn,room,seat\nEX999,Hall A,A01\n'), 'unknown or inactive student USN')
            self.assertFalse(ExamSeat.objects.exists())
            pasted = self.client.post(seating, {
                'action': 'upload', 'csv_text': 'usn,room,seat\nEX101,Hall A,A01\nEX102,Hall B,B09\n',
            })
            self.assertRedirects(pasted, seating)

            self.client.force_login(student)
            self.assertNotContains(self.client.get(student_page), 'Hall A')
            self.client.force_login(admin)
            self.assertRedirects(self.client.post(seating, {'action': 'publish'}), seating)
            self.client.force_login(student)
            page = self.client.get(student_page)
            self.assertContains(page, 'Hall A')
            self.assertContains(page, 'A01')
            self.assertNotContains(page, 'Hall B')
            self.assertNotContains(page, other.student_id)
            self.assertContains(self.client.get(reverse('dashboard')), f'/examinations/#exam-{exam.pk}')

            self.client.force_login(admin)
            self.assertContains(upload('usn,room,seat\nEX101,Hall C,C01\n'), 'must keep the published student list')
            self.assertRedirects(upload('usn,room,seat\nEX101,Hall C,C01\nEX102,Hall B,B09\n'), seating)
            self.client.force_login(student)
            self.assertContains(self.client.get(student_page), 'Room changed')
            self.assertContains(self.client.get(student_page), 'Hall C')
