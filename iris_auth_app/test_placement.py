from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from .models import AptitudeAttempt, AptitudeQuiz, InternshipBookmark, InternshipPost, IrisUser


class PlacementTests(TestCase):
    def setUp(self):
        self.student = IrisUser.objects.create_user(username='placement-student')
        self.staff = IrisUser.objects.create_user(username='placement-staff', is_staff=True)
        self.now = datetime(2026, 12, 3, 4, 30, tzinfo=timezone.utc)
        clock = patch('iris_auth_app.placement.timezone.now', return_value=self.now)
        self.clock = clock.start()
        self.addCleanup(clock.stop)

    def publish_quiz(self):
        data = {
            'title': 'Weekly challenge', 'opens_at': '2026-12-03T09:30',
            'closes_at': '2026-12-03T11:00', 'duration_minutes': '15',
            'questions-TOTAL_FORMS': '1', 'questions-INITIAL_FORMS': '0',
            'questions-0-topic': 'Percentages', 'questions-0-prompt': 'What is 25% of 80?',
            'questions-0-option_1': '10', 'questions-0-option_2': '20',
            'questions-0-option_3': '25', 'questions-0-option_4': '30',
            'questions-0-correct_option': '2', 'questions-0-explanation': 'Divide 80 by four.',
        }
        self.client.force_login(self.staff)
        editor = reverse('placement_new_quiz')
        self.assertContains(self.client.post(editor, {**data, 'action': 'preview'}), 'Student preview')
        self.assertFalse(AptitudeQuiz.objects.exists())
        response = self.client.post(editor, {**data, 'action': 'publish'})
        self.assertRedirects(response, reverse('placement_staff'))
        return AptitudeQuiz.objects.get()

    def test_quiz_times_out_and_releases_results_only_after_deadline(self):
        quiz = self.publish_quiz()
        question = quiz.questions.get()
        url = reverse('placement_take_quiz', args=[quiz.pk])
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse('placement_new_quiz')).status_code, 403)
        self.client.post(url, {'action': 'start'})
        attempt = AptitudeAttempt.objects.get()
        self.assertEqual(attempt.started_at, self.now)
        save = {'action': 'save', 'question': str(question.pk), 'choice': '1'}
        self.assertEqual(self.client.post(url, save).json(), {'saved': True})
        self.clock.return_value = self.now + timedelta(minutes=5)
        page = self.client.get(url)
        self.assertContains(page, 'data-remaining="600000"')
        self.assertContains(page, 'value="1" checked')
        self.assertNotContains(page, question.explanation)
        self.client.post(url, {'action': 'start'})
        self.assertEqual(AptitudeAttempt.objects.count(), 1)
        self.clock.return_value = self.now + timedelta(minutes=15)
        self.assertEqual(self.client.post(url, dict(save, choice='2')).status_code, 409)
        self.assertNotContains(self.client.get(url), question.explanation)
        self.clock.return_value = quiz.closes_at
        results = self.client.get(url)
        self.assertContains(results, 'Score 0/1')
        self.assertContains(results, question.explanation)
        self.assertContains(results, 'Practise this topic first')
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(reverse('placement_quiz_summary', args=[quiz.pk])), 'Missed by 1')

    def test_internship_staff_post_direct_link_and_student_tracking(self):
        data = {
            'title': 'Software internship', 'company': 'Example Company', 'mode': 'remote',
            'eligibility': 'Open to all semesters', 'deadline': '2026-12-10',
            'apply_url': 'https://www.linkedin.com/jobs/view/123456789/', 'is_open': 'on',
        }
        self.client.force_login(self.staff)
        self.assertRedirects(self.client.post(reverse('placement_new_internship'), data), reverse('placement_staff'))
        post = InternshipPost.objects.get()
        self.client.force_login(self.student)
        url = reverse('placement_internships')
        self.assertNotContains(self.client.get(url, {'mode': 'onsite'}), post.title)
        response = self.client.get(url, {'q': 'software', 'mode': 'remote'})
        self.assertContains(response, f'href="{data["apply_url"]}"')
        self.assertContains(response, 'Apply on LinkedIn')
        self.assertFalse(InternshipBookmark.objects.exists())
        self.client.post(url, {'internship': post.pk, 'action': 'saved'})
        self.client.post(url, {'internship': post.pk, 'action': 'applied'})
        self.assertEqual(InternshipBookmark.objects.get().status, 'applied')
        post.is_open = False
        post.save(update_fields=['is_open'])
        self.assertNotContains(self.client.get(url), 'Apply on LinkedIn')
