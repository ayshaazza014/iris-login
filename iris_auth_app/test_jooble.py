import json
from hashlib import sha256
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from .jooble import internship_feed
from .models import IrisUser


@override_settings(PLACEMENT_JOOBLE_API_KEY='test-india-key')
class JoobleFeedTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.client.force_login(IrisUser.objects.create_user(username='jooble-student'))

    @patch('iris_auth_app.jooble.urlopen')
    def test_renders_internship_results_and_reuses_cache(self, open_url):
        listing = {
            'title': 'Software Engineering Intern', 'link': 'https://in.jooble.org/jdp/123',
            'company': 'Example Company', 'location': 'Bengaluru',
        }
        response = open_url.return_value.__enter__.return_value
        response.read.return_value = json.dumps({'jobs': [
            listing, listing, dict(listing, title='Senior Engineer'),
            dict(listing, title='Design Intern', link='https://example.com/unexpected'),
        ]}).encode()
        url = reverse('placement_internships')
        page = self.client.get(url)
        self.assertContains(page, 'Software Engineering Intern', count=1)
        self.assertContains(page, listing['link'])
        self.assertNotContains(page, 'test-india-key')
        self.assertNotContains(page, 'Senior Engineer')
        self.assertNotContains(page, 'Design Intern')
        self.assertNotContains(self.client.get(url, {'q': 'Mumbai'}), listing['title'])
        open_url.assert_called_once()
        provider_request = open_url.call_args.args[0]
        self.assertEqual(provider_request.full_url, 'https://in.jooble.org/api/test-india-key')
        self.assertEqual(json.loads(provider_request.data)['location'], 'India')

    @patch('iris_auth_app.jooble._fetch_jobs', side_effect=OSError)
    def test_failed_refresh_serves_previous_results_and_throttles_retries(self, fetch):
        listing = {'title': 'Design Intern', 'link': 'https://in.jooble.org/jdp/1'}
        fingerprint = sha256(b'test-india-key').hexdigest()[:20]
        cache.set(f'placement:jooble:india:{fingerprint}:previous', [listing])
        self.assertEqual(internship_feed(), ([listing], 'cached'))
        self.assertEqual(internship_feed(), ([listing], 'cached'))
        fetch.assert_called_once()

    @override_settings(PLACEMENT_JOOBLE_API_KEY='')
    @patch('iris_auth_app.jooble.urlopen')
    def test_unconfigured_feed_is_visible_without_outbound_request(self, open_url):
        self.assertContains(self.client.get(reverse('placement_internships')), 'feed hasn’t been connected')
        open_url.assert_not_called()
