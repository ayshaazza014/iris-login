import json
import re
from hashlib import sha256
from http.client import HTTPException
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.cache import cache


REFRESH_SECONDS = 60 * 60
STALE_SECONDS = 24 * 60 * 60
MAX_RESPONSE_BYTES = 256 * 1024
INTERNSHIP = re.compile(r'\b(?:internships?|interns?)\b', re.IGNORECASE)


def _fetch_jobs(api_key):
    request = Request(
        f'https://in.jooble.org/api/{quote(api_key, safe="")}',
        data=json.dumps({
            'keywords': 'internship', 'location': 'India', 'page': 1, 'ResultOnPage': 40,
        }).encode('utf-8'),
        headers={'Content-Type': 'application/json', 'Accept': 'application/json'},
        method='POST',
    )
    with urlopen(request, timeout=4) as response:
        payload = response.read(MAX_RESPONSE_BYTES + 1)
    if len(payload) > MAX_RESPONSE_BYTES:
        raise ValueError('Unexpected feed size.')
    data = json.loads(payload)
    if not isinstance(data, dict) or not isinstance(data.get('jobs'), list):
        raise ValueError('Unexpected feed format.')
    listings = []
    seen = set()
    for job in data['jobs']:
        if not isinstance(job, dict):
            continue
        title = _field(job, 'title')
        link = _field(job, 'link', 2000)
        try:
            url = urlsplit(link)
        except ValueError:
            continue
        host = url.hostname or ''
        if url.scheme != 'https' or not (host == 'jooble.org' or host.endswith('.jooble.org')):
            continue
        if not INTERNSHIP.search(title) or link in seen:
            continue
        seen.add(link)
        listings.append({
            'title': title, 'link': link, 'company': _field(job, 'company'),
            'location': _field(job, 'location'),
        })
    return listings


def _field(job, key, maximum=180):
    value = job.get(key)
    return value.strip()[:maximum] if isinstance(value, str) else ''


def internship_feed():
    api_key = settings.PLACEMENT_JOOBLE_API_KEY.strip()
    if not api_key:
        return [], 'unconfigured'
    fingerprint = sha256(api_key.encode()).hexdigest()[:20]
    key = f'placement:jooble:india:{fingerprint}'
    recent = cache.get(f'{key}:recent')
    if recent is not None:
        return recent, 'live'
    if cache.add(f'{key}:refresh', True, timeout=REFRESH_SECONDS):
        try:
            listings = _fetch_jobs(api_key)
        except (OSError, ValueError, HTTPException):
            pass
        else:
            cache.set(f'{key}:recent', listings, timeout=REFRESH_SECONDS)
            cache.set(f'{key}:previous', listings, timeout=STALE_SECONDS)
            return listings, 'live'
    previous = cache.get(f'{key}:previous')
    return (previous, 'cached') if previous is not None else ([], 'unavailable')
