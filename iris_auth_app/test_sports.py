from datetime import date, datetime, time
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from .models import IrisUser, SportsMatch, SportsRegistration, SportsTrial
from .sports import CAMPUS_TIMEZONE


class CampusSportsTests(TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 3, 10, tzinfo=CAMPUS_TIMEZONE)
        for target in ('iris_auth_app.sports.campus_now', 'iris_auth_app.views.campus_now'):
            clock = patch(target, side_effect=lambda: self.now)
            clock.start()
            self.addCleanup(clock.stop)
        self.first = IrisUser.objects.create_user(username='first-athlete')
        self.second = IrisUser.objects.create_user(username='second-athlete')
        self.trial = SportsTrial.objects.create(
            sport='Badminton', venue='Indoor court', date=date(2026, 12, 4),
            starts_at=time(14), ends_at=time(14, 30), signup_deadline=date(2026, 12, 4),
            capacity=1, beginners_welcome=True,
        )
        self.url = reverse('student_sports')
        self.client.force_login(self.first)

    def register(self, action='join'):
        return self.client.post(self.url, {'trial': self.trial.pk, 'action': action}, follow=True)

    def test_reports_afternoon_timetable_conflict_and_voluntary_join(self):
        page = self.client.get(self.url)
        self.assertContains(page, 'Beginners welcome')
        self.assertContains(page, 'Clashes with your timetable')
        self.assertContains(page, '1:45 PM')
        self.assertContains(self.register(), 'Your place is confirmed.')

    def test_capacity_duplicate_and_cancellation(self):
        self.register()
        self.assertContains(self.register(), 'Your place is already confirmed.')
        self.client.force_login(self.second)
        self.assertContains(self.register(), 'This trial is full.')
        self.client.force_login(self.first)
        self.assertContains(self.register('cancel'), 'Your registration was cancelled.')
        self.client.force_login(self.second)
        self.assertContains(self.register(), 'Your place is confirmed.')
        self.assertEqual(SportsRegistration.objects.get().student, self.second)

    def test_registration_closes_and_admin_can_see_roster(self):
        self.register()
        self.trial.signup_deadline = date(2026, 12, 2)
        self.trial.save(update_fields=['signup_deadline'])
        self.client.force_login(self.second)
        self.assertContains(self.register(), 'Registration has closed')
        admin = IrisUser.objects.create_superuser(username='sports-admin', password='testing-only')
        self.client.force_login(admin)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        roster = self.client.get(reverse('admin:iris_auth_app_sportstrial_change', args=[self.trial.pk]))
        self.assertContains(roster, self.first.username)

    def test_staff_can_publish_in_portal_and_see_student_signup(self):
        staff = IrisUser.objects.create_user(username='sports-coordinator', is_staff=True)
        staff_url = reverse('staff_sports')
        self.assertEqual(self.client.get(staff_url).status_code, 403)
        self.client.force_login(staff)
        self.assertContains(self.client.get(reverse('staff_dashboard')), 'Manage sports trials')
        self.assertRedirects(self.client.post(staff_url, {
            'sport': 'Cricket', 'venue': 'Main ground', 'date': '2026-12-05',
            'starts_at': '14:00', 'ends_at': '15:00', 'signup_deadline': '2026-12-04',
            'capacity': 20, 'eligibility': 'Open to all students',
        }), staff_url)
        cricket = SportsTrial.objects.get(sport='Cricket')
        self.client.force_login(self.first)
        self.assertContains(self.client.get(self.url), 'Cricket')
        self.client.post(self.url, {'trial': cricket.pk, 'action': 'join'})
        self.client.force_login(staff)
        self.assertContains(self.client.get(staff_url), '1 of 20 registered')
        self.assertContains(self.client.get(staff_url), self.first.username)

    def test_fixture_becomes_a_champion_after_staff_publish_the_final_result(self):
        staff = IrisUser.objects.create_user(username='fixture-coordinator', is_staff=True)
        staff_url = reverse('staff_sports')
        self.client.force_login(staff)
        self.assertRedirects(self.client.post(staff_url, {
            'action': 'fixture', 'sport': 'Volleyball', 'event': 'Civil Cup',
            'team_one': 'Civil A', 'team_two': 'Civil B', 'venue': 'Court A',
            'date': '2026-12-04', 'starts_at': '14:00', 'is_final': 'on',
        }), staff_url)
        match = SportsMatch.objects.get(event='Civil Cup')
        result = reverse('staff_sports_result', args=[match.pk])
        self.assertContains(self.client.post(result, {'outcome': 'home'}), 'after the match has started')
        self.client.force_login(self.first)
        self.assertContains(self.client.get(self.url), 'Civil Cup')
        self.assertEqual(self.client.post(result, {'outcome': 'home'}).status_code, 403)
        self.now = datetime(2026, 12, 4, 16, tzinfo=CAMPUS_TIMEZONE)
        self.client.force_login(staff)
        self.assertRedirects(self.client.post(result, {'outcome': 'home', 'score': '3–1'}), staff_url)
        self.client.force_login(self.first)
        page = self.client.get(self.url)
        self.assertContains(page, 'Winner of Civil Cup')
        self.assertContains(page, '3–1')
