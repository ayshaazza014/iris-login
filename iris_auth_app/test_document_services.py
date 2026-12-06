from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .models import DocumentRequest, IrisUser


class DocumentServicesTests(TestCase):
    def test_report_filters_received_requests_and_keeps_open_age_scoped_to_staff(self):
        now = datetime(2026, 12, 3, 10, tzinfo=timezone.utc)
        student = IrisUser.objects.create_user(username='report-student')
        staff = IrisUser.objects.create_user(username='report-office', is_staff=True)
        other = IrisUser.objects.create_user(username='report-other', is_staff=True)
        admin = IrisUser.objects.create_superuser(username='report-admin', password='testing-only')

        def add(assignee, status, age, ready_hours=None):
            created = now - timedelta(days=age)
            history = [{'status': 'Ready', 'at': (created + timedelta(hours=ready_hours)).isoformat()}] if ready_hours else []
            item = DocumentRequest.objects.create(
                student=student, assignee=assignee, kind='study', purpose='Testing report', status=status, history=history,
            )
            DocumentRequest.objects.filter(pk=item.pk).update(created_at=created)

        add(staff, 'ready', 3, 12)
        add(staff, 'ready', 4, 36)
        add(staff, 'ready', 5)
        add(staff, 'processing', 12)
        add(other, 'assigned', 1)
        add(None, 'submitted', 2)
        add(staff, 'declined', 1)
        url = reverse('office_document_report')
        with patch('iris_auth_app.document_services.timezone.now', return_value=now):
            self.client.force_login(staff)
            response = self.client.get(url)
            self.assertContains(response, 'chartjs-4.6.2.min.js')
            self.assertEqual(response.context['received'], 5)
            self.assertEqual(response.context['ready'], 3)
            self.assertEqual(response.context['median_hours'], 24)
            self.assertEqual(response.context['timed_requests'], 2)
            self.assertEqual(response.context['age_rows'][-1], ('8+ days', 1))
            self.assertIn('no-store', response['Cache-Control'])
            fragment = self.client.get(url, {'days': '7'}, HTTP_HX_REQUEST='true')
            self.assertContains(fragment, 'Requests received in the last 7 days')
            self.assertNotContains(fragment, '<!DOCTYPE html>')
            self.assertEqual(fragment.context['received'], 4)
            self.assertEqual(fragment.context['open_count'], 1)
            self.assertContains(fragment, '?status=ready&amp;days=7')
            self.assertContains(fragment, '?age=8-plus')
            queue = reverse('office_documents')
            ready_queue = self.client.get(queue, {'status': 'ready', 'days': '7'})
            self.assertContains(ready_queue, 'Ready requests received in the last 7 days')
            self.assertEqual(len(ready_queue.context['items']), 3)
            older_queue = self.client.get(queue, {'age': '8-plus'})
            self.assertContains(older_queue, 'Open requests waiting 8+ days')
            self.assertEqual([item.status for item in older_queue.context['items']], ['processing'])
            self.assertEqual(len(self.client.get(queue, {'age': '0-2'}).context['items']), 0)
            self.client.force_login(admin)
            self.assertEqual(self.client.get(url).context['open_count'], 3)
            self.client.force_login(student)
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_loan_bundle_assignment_reply_and_private_delivery(self):
        student = IrisUser.objects.create_user(username='document-student')
        other = IrisUser.objects.create_user(username='another-student')
        staff = IrisUser.objects.create_user(username='office-assignee', is_staff=True)
        other_staff = IrisUser.objects.create_user(username='other-office-staff', is_staff=True)
        admin = IrisUser.objects.create_superuser(username='document-admin', password='testing-only')
        self.client.force_login(student)
        student_url = reverse('student_documents')
        self.assertRedirects(self.client.post(student_url, {
            'kind': 'loan_bundle', 'purpose': 'Education loan', 'institution': 'Example Bank',
        }), student_url)
        self.assertEqual(set(DocumentRequest.objects.values_list('kind', flat=True)), {'loan', 'hostel_fee'})
        item = DocumentRequest.objects.get(kind='loan')
        detail = reverse('document_detail', args=[item.pk])
        download = reverse('document_download', args=[item.pk])

        self.client.force_login(admin)
        self.assertContains(self.client.get(reverse('office_documents'), {'queue': 'unassigned'}), 'Education loan bonafide letter')
        self.assertRedirects(self.client.post(detail, {'assignee': staff.pk}), detail)
        self.client.force_login(other_staff)
        self.assertEqual(self.client.get(detail).status_code, 404)
        self.client.force_login(staff)
        self.assertRedirects(self.client.post(detail, {'status': 'needs_info', 'note': 'Confirm address.'}), detail)
        self.client.force_login(student)
        self.assertContains(self.client.get(detail), 'Confirm address.')
        self.assertRedirects(self.client.post(detail, {'note': 'Address confirmed.'}), detail)
        self.client.force_login(staff)
        pdf = b'%PDF-1.4\nDemo document'
        self.assertRedirects(self.client.post(detail, {
            'status': 'ready', 'document': SimpleUploadedFile('bonafide.pdf', pdf),
        }), detail)
        self.assertEqual(self.client.post(detail, {'status': 'declined', 'note': 'Reopen'}).status_code, 403)
        self.client.force_login(other)
        self.assertEqual(self.client.get(download).status_code, 404)
        self.client.force_login(student)
        response = self.client.get(download)
        self.assertEqual(response.content, pdf)
        self.assertEqual(response['Cache-Control'], 'private, no-store')
        self.assertContains(self.client.get(detail), 'Download issued PDF')
