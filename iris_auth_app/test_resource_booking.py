from datetime import date, datetime, time
from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from .models import CampusResource, IrisUser, ResourceBooking, ResourceSlot
from .sports import CAMPUS_TIMEZONE


@patch('iris_auth_app.resource_booking.campus_now', return_value=datetime(2026, 12, 3, 9, tzinfo=CAMPUS_TIMEZONE))
class ResourceBookingTests(TestCase):
    def setUp(self):
        self.first = IrisUser.objects.create_user(username='student-one')
        self.second = IrisUser.objects.create_user(username='student-two')
        self.staff = IrisUser.objects.create_user(username='slot-staff', is_staff=True)
        self.resource = CampusResource.objects.create(name='Test lab', location='Engineering block')
        self.slot = ResourceSlot.objects.create(
            resource=self.resource, date=date(2026, 12, 4), starts_at=time(14), ends_at=time(15),
        )
        self.action = reverse('student_resource_slot', args=[self.slot.pk])
        self.staff_action = reverse('staff_resource_slot', args=[self.slot.pk])

    def test_students_see_clash_and_only_one_can_book_until_cancelled(self, _now):
        self.client.force_login(self.first)
        self.assertContains(self.client.get(reverse('student_resource_booking')), 'Timetable clash')
        self.assertContains(self.client.post(self.action, {'action': 'book'}, follow=True), 'Booking confirmed.')
        self.client.force_login(self.second)
        self.assertContains(self.client.post(self.action, {'action': 'cancel'}, follow=True), 'You have no booking')
        self.assertContains(self.client.post(self.action, {'action': 'book'}, follow=True), 'This slot is already booked.')
        with self.assertRaises(IntegrityError), transaction.atomic():
            ResourceBooking.objects.create(slot=self.slot, student=self.second)
        self.client.force_login(self.first)
        self.assertContains(self.client.post(self.action, {'action': 'cancel'}, follow=True), 'The slot is available again.')
        self.client.force_login(self.second)
        self.assertContains(self.client.post(self.action, {'action': 'book'}, follow=True), 'Booking confirmed.')
        self.assertEqual(self.slot.bookings.filter(cancelled_at__isnull=True).get().student, self.second)

    def test_staff_publish_and_block_only_unbooked_slots(self, _now):
        staff_page = reverse('staff_resource_booking')
        self.client.force_login(self.first)
        self.assertEqual(self.client.get(staff_page).status_code, 403)
        self.client.force_login(self.staff)
        details = {'action': 'slot', 'resource': self.resource.pk, 'date': '2026-12-04',
                   'starts_at': '14:30', 'ends_at': '15:30'}
        self.assertContains(self.client.post(staff_page, details), 'overlaps an existing slot')
        self.assertRedirects(self.client.post(staff_page, dict(details, starts_at='15:00')), staff_page)
        self.assertContains(self.client.post(self.staff_action, {'action': 'block'}, follow=True), 'Slot blocked.')
        self.client.force_login(self.first)
        self.assertContains(self.client.post(self.action, {'action': 'book'}, follow=True), 'Staff have blocked this slot.')
        self.client.force_login(self.staff)
        self.assertContains(self.client.post(self.staff_action, {'action': 'reopen'}, follow=True), 'Slot reopened.')
        ResourceBooking.objects.create(slot=self.slot, student=self.first)
        blocked = self.client.post(self.staff_action, {'action': 'block'}, follow=True)
        self.assertContains(blocked, 'An active booking already exists')
        self.assertContains(blocked, self.first.username)
        self.slot.refresh_from_db()
        self.assertFalse(self.slot.blocked)
