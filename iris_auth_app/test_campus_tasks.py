from datetime import datetime, time, timedelta
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from .models import AptitudeQuiz, DocumentRequest, IrisUser, OnDutyRequest, SportsRegistration, SportsTrial
from .sports import CAMPUS_TIMEZONE


class CampusTasksTests(TestCase):
    def test_dashboard_links_to_current_tasks_for_the_signed_in_student(self):
        now = datetime(2026, 12, 3, 10, tzinfo=CAMPUS_TIMEZONE)
        student = IrisUser.objects.create_user(username='campus-task-student')
        other = IrisUser.objects.create_user(username='campus-task-other')
        request = DocumentRequest.objects.create(
            student=student, kind=DocumentRequest.Kind.LOAN, purpose='Loan', status=DocumentRequest.Status.NEEDS_INFO,
        )
        DocumentRequest.objects.create(
            student=other, kind=DocumentRequest.Kind.CLASS_10, purpose='Other request', status=DocumentRequest.Status.NEEDS_INFO,
        )
        OnDutyRequest.objects.create(
            student=student, subject='Mathematics-I', date=now.date(), reason='Demo', photo=b'photo',
            reviewed_at=now, status=OnDutyRequest.Status.APPROVED,
        )
        AptitudeQuiz.objects.create(
            title='Demo deadline', opens_at=now - timedelta(hours=1), closes_at=now + timedelta(days=1),
            duration_minutes=15, published_week=now.date(),
        )
        for sport in ('Available trial', 'Already joined'):
            trial = SportsTrial.objects.create(
                sport=sport, venue='Ground', date=now.date() + timedelta(days=1), starts_at=time(14),
                ends_at=time(15), signup_deadline=now.date(), capacity=3,
            )
        SportsRegistration.objects.create(trial=trial, student=student)
        self.client.force_login(student)
        with patch('iris_auth_app.campus_tasks.campus_now', return_value=now):
            response = self.client.get(reverse('dashboard'))
        self.assertContains(response, 'My Campus Tasks')
        self.assertContains(response, 'Needs your reply')
        self.assertContains(response, reverse('document_detail', args=[request.pk]))
        self.assertContains(response, 'On Duty approved')
        self.assertContains(response, 'Demo deadline')
        self.assertContains(response, 'Available trial')
        self.assertNotContains(response, 'Already joined')
        self.assertNotContains(response, 'Class 10 certificate')
