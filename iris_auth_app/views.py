import collections
import json
import logging
import os
import struct
import threading
import time
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

import cv2
import numpy as np
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.http import Http404, HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import content_disposition_header
from django.views.decorators.http import require_http_methods

from .attendance_planner import AttendancePlannerForm, build_planner_records
from .campus_tasks import student_tasks
from .resource_booking import booking_overview

from .models import (
    DEPARTMENT_CHOICES,
    SEMESTER_CHOICES,
    SECTION_CHOICES,
    AttendanceEntry,
    AttendanceRecord,
    FeeRecord,
    InternalMark,
    IrisTemplate,
    IrisUser,
    OnDutyRequest,
    PaymentRecord,
    SportsTrial,
    SportsMatch,
    StudyResource,
)
from .on_duty import OnDutyForm, approved_on_duty_ids, lock_students, review_request, submit_request
from .sports import (
    SportsFixtureForm, SportsResultForm, SportsTrialForm, campus_now, change_registration, trial_cards, trial_start,
)
from .staff_enrollment import StaffEnrollmentForm
from .services import (
    TEMPLATE_ENCODING_VERSION,
    detect_face_and_iris,
    ensure_iris_template_for_user,
    extract_face_embedding,
    extract_facial_features,
    extract_secondary_template_from_image,
    extract_template_from_image,
    identify_user_from_iris_result,
    verify_iris_for_user,
)


logger = logging.getLogger(__name__)

MAX_CAPTURE_BYTES = 8 * 1024 * 1024
MAX_CAPTURE_WIDTH = 8192
MAX_CAPTURE_HEIGHT = 8192
MAX_CAPTURE_PIXELS = 20 * 1024 * 1024
# Large phone photos are accepted, then downscaled before the OpenCV pipeline
# so detection cost stays bounded and iris texture remains usable.
PROCESSING_MAX_DIMENSION = 1600

DEFAULT_RATE_LIMIT_ATTEMPTS = int(os.environ.get('IRIS_AUTH_RATE_LIMIT_ATTEMPTS', '30'))
DEFAULT_RATE_LIMIT_WINDOW = int(os.environ.get('IRIS_AUTH_RATE_LIMIT_WINDOW', '60'))


class InMemoryRateLimiter:
    """
    Sliding window in-memory rate limiter per IP / action
    to mitigate DoS / brute-force floods of CPU-intensive OpenCV calls.

    Note: In multi-worker deployments (e.g. Gunicorn/uWSGI), each worker has its own
    process-local memory. For production multi-process clusters, back with Redis or cache.
    """

    def __init__(self, max_attempts=DEFAULT_RATE_LIMIT_ATTEMPTS, window_seconds=DEFAULT_RATE_LIMIT_WINDOW):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._records = collections.defaultdict(list)
        self._lock = threading.Lock()
        self._last_cleanup = time.time()

    def _cleanup_expired(self, now):
        """Evict stale keys to prevent unbounded memory growth."""
        if (now - self._last_cleanup < 60) and len(self._records) < 500:
            return
        self._last_cleanup = now
        stale_keys = []
        for key, timestamps in list(self._records.items()):
            valid = [t for t in timestamps if t > now - self.window_seconds]
            if not valid:
                stale_keys.append(key)
            else:
                self._records[key] = valid
        for key in stale_keys:
            self._records.pop(key, None)

    def is_limited(self, key, max_attempts=None, window_seconds=None):
        limit = max_attempts if max_attempts is not None else self.max_attempts
        window = window_seconds if window_seconds is not None else self.window_seconds
        now = time.time()
        cutoff = now - window
        with self._lock:
            self._cleanup_expired(now)
            timestamps = self._records[key]
            valid = [t for t in timestamps if t > cutoff]
            if len(valid) >= limit:
                self._records[key] = valid
                return True
            valid.append(now)
            self._records[key] = valid
            return False

    def clear(self):
        with self._lock:
            self._records.clear()
            self._last_cleanup = time.time()


_rate_limiter = InMemoryRateLimiter()


def get_client_ip(request):
    """
    Extract client IP address. To prevent header spoofing (BUG-001), X-Forwarded-For
    is only inspected if IRIS_TRUST_PROXY_HEADERS is explicitly enabled in settings,
    in which case the last hop (closest to reverse proxy) is used.
    """
    trust_proxy = getattr(settings, 'IRIS_TRUST_PROXY_HEADERS', False) or (
        os.environ.get('IRIS_TRUST_PROXY_HEADERS', 'false').lower() in ('1', 'true', 'yes')
    )
    if trust_proxy:
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            return x_forwarded_for.split(',')[-1].strip()
    return request.META.get('REMOTE_ADDR', '127.0.0.1')


def is_rate_limited(request, action='default', max_attempts=None, window_seconds=None):
    ip = get_client_ip(request)
    key = f"{ip}:{action}"
    return _rate_limiter.is_limited(key, max_attempts=max_attempts, window_seconds=window_seconds)


def _inspect_image_dimensions(data):
    """
    Safely inspect image binary headers to extract (width, height)
    without decompressing image pixel data in memory (DoS / Decompression Bomb protection).
    Supports PNG, JPEG, and WebP.
    """
    if not data or len(data) < 16:
        return None

    # PNG format
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        if len(data) >= 24:
            try:
                width, height = struct.unpack('>II', data[16:24])
                return width, height
            except struct.error:
                return None
        return None

    # JPEG format
    if data.startswith(b'\xff\xd8'):
        offset = 2
        data_len = len(data)
        while offset < data_len:
            if data[offset] != 0xff:
                return None
            while offset < data_len and data[offset] == 0xff:
                offset += 1
            if offset >= data_len:
                return None
            marker = data[offset]
            offset += 1
            if marker in (0xd8, 0xd9, 0x01) or (0xd0 <= marker <= 0xd7):
                continue
            if offset + 2 > data_len:
                return None
            try:
                seg_len = struct.unpack('>H', data[offset:offset + 2])[0]
            except struct.error:
                return None
            if seg_len < 2:
                return None
            if 0xc0 <= marker <= 0xcf and marker not in (0xc4, 0xc8, 0xcc):
                if offset + 7 > data_len:
                    return None
                try:
                    height, width = struct.unpack('>HH', data[offset + 3:offset + 7])
                    return width, height
                except struct.error:
                    return None
            offset += seg_len
        return None

    # WebP format
    if data.startswith(b'RIFF') and len(data) >= 30 and data[8:12] == b'WEBP':
        chunk = data[12:16]
        if chunk == b'VP8 ' and len(data) >= 30:
            width = (data[26] | (data[27] << 8)) & 0x3fff
            height = (data[28] | (data[29] << 8)) & 0x3fff
            return width, height
        elif chunk == b'VP8L' and len(data) >= 25:
            b0, b1, b2, b3 = data[21:25]
            width = 1 + (((b1 & 0x3f) << 8) | b0)
            height = 1 + (((b3 & 0x0f) << 10) | (b2 << 2) | ((b1 & 0xc0) >> 6))
            return width, height
        elif chunk == b'VP8X' and len(data) >= 30:
            width = 1 + (data[24] | (data[25] << 8) | (data[26] << 16))
            height = 1 + (data[27] | (data[28] << 8) | (data[29] << 16))
            return width, height

    return None


def _get_detection_payload(image):
    if image is None:
        return {'face_detected': False, 'eyes_detected': 0, 'iris_detected': False}
    try:
        det = detect_face_and_iris(image)
        return {
            'face_detected': bool(det.get('face_detected')),
            'eyes_detected': int(det.get('eyes_detected', 0)),
            'iris_detected': bool(det.get('iris_detected')),
        }
    except Exception:
        return {'face_detected': False, 'eyes_detected': 0, 'iris_detected': False}


def _decode_capture(uploaded_file):
    if uploaded_file is None:
        raise ValidationError('Please upload an iris image or capture one with the camera before continuing.')
    if uploaded_file.size > MAX_CAPTURE_BYTES:
        raise ValidationError('The image is too large. Please capture an image under 8 MB.')

    image_bytes = uploaded_file.read(MAX_CAPTURE_BYTES + 1)
    if len(image_bytes) > MAX_CAPTURE_BYTES:
        raise ValidationError('The image is too large. Please capture an image under 8 MB.')

    # Inspect image dimensions from header before calling cv2.imdecode
    dims = _inspect_image_dimensions(image_bytes)
    if dims is None:
        raise ValidationError('The uploaded file is not a readable PNG or JPEG image. Please capture it again.')
    header_width, header_height = dims
    if (
        header_width <= 0
        or header_height <= 0
        or header_width > MAX_CAPTURE_WIDTH
        or header_height > MAX_CAPTURE_HEIGHT
        or (header_width * header_height) > MAX_CAPTURE_PIXELS
    ):
        raise ValidationError(
            'The image dimensions are invalid or too large. Use a photo under 20 megapixels (for example 4032x3024).'
        )

    try:
        image = cv2.imdecode(np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
    except cv2.error as exc:
        raise ValidationError('The uploaded image could not be decoded. Please capture a new PNG or JPEG image.') from exc
    if image is None:
        raise ValidationError('The uploaded file is not a readable PNG or JPEG image. Please capture it again.')
    height, width = image.shape[:2]
    if (
        width <= 0
        or height <= 0
        or width > MAX_CAPTURE_WIDTH
        or height > MAX_CAPTURE_HEIGHT
        or (width * height) > MAX_CAPTURE_PIXELS
    ):
        raise ValidationError(
            'The image dimensions are invalid or too large. Use a photo under 20 megapixels (for example 4032x3024).'
        )

    longest_edge = max(width, height)
    if longest_edge > PROCESSING_MAX_DIMENSION:
        scale = PROCESSING_MAX_DIMENSION / float(longest_edge)
        image = cv2.resize(
            image,
            (max(1, int(round(width * scale))), max(1, int(round(height * scale)))),
            interpolation=cv2.INTER_AREA,
        )
    return image


@require_http_methods(["GET"])
def home(request):
    return render(request, 'iris_auth_app/home.html')


@require_http_methods(["GET", "POST"])
def register_view(request):
    def _register_ctx(username='', display_name='', student_id='', student_department='', semester='', section=''):
        return {
            'form_username': username,
            'form_display_name': display_name,
            'form_student_id': student_id,
            'form_student_department': student_department,
            'form_semester': semester,
            'form_section': section,
            'department_choices': DEPARTMENT_CHOICES,
            'semester_choices': SEMESTER_CHOICES,
            'section_choices': SECTION_CHOICES,
            'can_register_staff': bool(request.user.is_authenticated and request.user.is_superuser),
        }

    if request.method == 'POST':
        role = request.POST.get('role', 'student').strip().lower()
        if role == 'staff':
            if not (request.user.is_authenticated and request.user.is_superuser):
                messages.error(request, 'Only authorized administrators can register staff accounts.')
                return render(request, 'iris_auth_app/register.html', _register_ctx())
            return staff_register_view(request)
        if is_rate_limited(request, action='register'):
            return HttpResponse('Too many attempts. Please try again later.', status=429)

        username = request.POST.get('username', '').strip()
        display_name = request.POST.get('display_name', '').strip()
        student_id = request.POST.get('student_id', '').strip()
        email = request.POST.get('email', '').strip()
        student_department = request.POST.get('student_department', '').strip()
        semester = request.POST.get('student_semester', '').strip()
        section = request.POST.get('student_section', '').strip().upper()
        uploaded_file = request.FILES.get('capture')
        ctx = _register_ctx(
            username,
            display_name,
            student_id,
            student_department,
            semester,
            section,
        )

        if role != 'student':
            messages.error(request, 'Please use the student registration form.')
            return render(request, 'iris_auth_app/register.html', ctx)

        # Check authorized enrollment policy (BUG-015 / TRD FR-05)
        if not getattr(settings, 'IRIS_ALLOW_OPEN_REGISTRATION', True) and not (request.user.is_authenticated and request.user.is_staff):
            messages.error(request, 'Self-service registration is disabled. Contact staff for authorized enrollment.')
            return render(request, 'iris_auth_app/register.html', ctx)

        if not username or not display_name or not student_id:
            messages.error(request, 'Please complete all account fields.')
            return render(request, 'iris_auth_app/register.html', ctx)

        valid_departments = {choice[0] for choice in DEPARTMENT_CHOICES}
        valid_semesters = {choice[0] for choice in SEMESTER_CHOICES}
        valid_sections = {choice[0] for choice in SECTION_CHOICES}
        if (
            student_department not in valid_departments
            or semester not in valid_semesters
            or section not in valid_sections
        ):
            messages.error(request, 'Please select a valid Department, Semester, and Section.')
            return render(request, 'iris_auth_app/register.html', ctx)

        if student_department != 'CSE' and section == 'B':
            messages.error(request, 'Section B is available only for CSE students.')
            return render(request, 'iris_auth_app/register.html', ctx)

        if IrisUser.objects.filter(username__iexact=username).exists():
            messages.error(
                request,
                'An account with this username already exists. Do not register it again; ask authorized staff to re-enroll its iris.',
            )
            return render(request, 'iris_auth_app/register.html', ctx)

        if IrisUser.objects.filter(student_id__iexact=student_id).exists():
            messages.error(
                request,
                'An account with this student ID already exists. Do not register it again; ask authorized staff to re-enroll its iris.',
            )
            return render(request, 'iris_auth_app/register.html', ctx)

        if uploaded_file is None:
            messages.error(request, 'Please upload an iris image or capture one with the camera before creating the account.')
            return render(request, 'iris_auth_app/register.html', ctx)

        try:
            image = _decode_capture(uploaded_file)
            code, mask = extract_template_from_image(image)
            sec_code, sec_mask = extract_secondary_template_from_image(image)
            facial_features = extract_facial_features(image)
            face_embedding = extract_face_embedding(image)
            with transaction.atomic():
                user = IrisUser.objects.create_user(
                    username=username,
                    display_name=display_name,
                    student_id=student_id,
                    email=email,
                    department=student_department,
                    semester=semester,
                    section=section,
                    password=None,
                )
                ensure_iris_template_for_user(
                    user,
                    code,
                    mask,
                    secondary_code_array=sec_code,
                    secondary_mask_array=sec_mask,
                    facial_features_array=facial_features,
                    face_embedding_array=face_embedding,
                )

            messages.success(request, f'Enrollment successful for {user.display_name}. You can now log in using your iris.')
            return redirect('login')
        except ValidationError as exc:
            messages.error(request, str(exc))
            return render(request, 'iris_auth_app/register.html', ctx)
        except IntegrityError:
            messages.error(request, 'That username or student ID was registered at the same time. Please check the values and try again.')
            return render(request, 'iris_auth_app/register.html', ctx)
        except (cv2.error, ImportError, OSError, TypeError, ValueError, AttributeError):
            logger.exception('Unexpected error while enrolling an iris account.')
            messages.error(request, 'Iris enrollment failed. Please capture a clearer eye image and try again.')
            return render(request, 'iris_auth_app/register.html', ctx)

    return render(request, 'iris_auth_app/register.html', _register_ctx())


@require_http_methods(["GET", "POST"])
def staff_login_view(request):
    context = _login_render_context(staff_only=True)
    context['identifier'] = request.POST.get('identifier', '').strip()
    if request.method == 'POST':
        is_ajax = (
            request.headers.get('x-requested-with') == 'XMLHttpRequest'
            or 'application/json' in request.headers.get('accept', '')
            or request.POST.get('ajax') == 'true'
        )

        max_attempts = 60 if is_ajax else None
        if is_rate_limited(request, action='staff_login', max_attempts=max_attempts):
            if is_ajax:
                resp = JsonResponse(
                    {'status': 'rate_limited', 'message': 'Too many live scan attempts. Pausing briefly...'},
                    status=429,
                )
                resp['Retry-After'] = '5'
                return resp
            resp = HttpResponse('Too many attempts. Please try again later.', status=429)
            resp['Retry-After'] = '5'
            return resp

        if not context['has_enrolled_accounts']:
            payload = _no_template_payload(staff_only=True)
            if is_ajax:
                return JsonResponse(payload)
            messages.error(request, payload['message'])
            return render(request, 'iris_auth_app/staff_login.html', context)

        identifier = context['identifier']
        try:
            image = _decode_capture(request.FILES.get('capture'))
            det_info = _get_detection_payload(image) if is_ajax else None
            if identifier:
                user = verify_iris_for_user(identifier, image)
                if user is not None:
                    if not user.is_staff or not user.is_active:
                        logger.warning('Iris identification returned a non-staff user for staff login.')
                        msg = 'Iris not recognized or not authorized. Please try again.'
                        if is_ajax:
                            return JsonResponse({'status': 'retry', 'message': msg})
                        messages.error(request, msg)
                        return render(request, 'iris_auth_app/staff_login.html', context)

                    login(request, user)
                    if is_ajax:
                        resp_data = {
                            'status': 'success',
                            'redirect_url': '/staff/dashboard/',
                            'username': user.username,
                            'display_name': user.display_name or user.username,
                        }
                        if det_info:
                            resp_data['detection'] = det_info
                        return JsonResponse(resp_data)
                    messages.success(request, f'Staff iris verification succeeded for {user.display_name or user.username}.')
                    return redirect('staff_dashboard')

                msg = _iris_login_failure_message('no_match', staff_only=True)
                if is_ajax:
                    return JsonResponse({'status': 'retry', 'message': msg})
                messages.error(request, msg)
                return render(request, 'iris_auth_app/staff_login.html', context)

            user, failure_reason = identify_user_from_iris_result(image, staff_only=True)
            if user is None:
                if failure_reason == 'no_templates':
                    payload = _no_template_payload(staff_only=True)
                    if is_ajax:
                        return JsonResponse(payload)
                    messages.error(request, payload['message'])
                    return render(request, 'iris_auth_app/staff_login.html', context)
                msg = _iris_login_failure_message(failure_reason, staff_only=True)
                if is_ajax:
                    return JsonResponse({'status': 'retry', 'message': msg})
                messages.error(request, msg)
                return render(request, 'iris_auth_app/staff_login.html', context)

            if not user.is_staff:
                logger.warning('Iris identification returned a non-staff user for staff login.')
                msg = 'Iris not recognized or not authorized. Please try again.'
                if is_ajax:
                    return JsonResponse({'status': 'retry', 'message': msg})
                messages.error(request, msg)
                return render(request, 'iris_auth_app/staff_login.html', context)

            login(request, user)
            if is_ajax:
                resp_data = {
                    'status': 'success',
                    'redirect_url': '/staff/dashboard/',
                    'username': user.username,
                    'display_name': user.display_name or user.username,
                }
                if det_info:
                    resp_data['detection'] = det_info
                return JsonResponse(resp_data)
            messages.success(request, f'Staff iris verification succeeded for {user.display_name or user.username}.')
            return redirect('staff_dashboard')
        except ValidationError as exc:
            logger.warning("[LOGIN_EXC] %s", exc)
            if is_ajax:
                return JsonResponse({'status': 'retry', 'message': str(exc)})
            messages.error(request, str(exc))
            return render(request, 'iris_auth_app/staff_login.html', context)
        except (cv2.error, ImportError, OSError, TypeError, ValueError, AttributeError):
            logger.exception('Unexpected error while processing a staff iris login.')
            if is_ajax:
                return JsonResponse({'status': 'retry', 'message': 'Scan processing issue. Retrying...'})
            messages.error(request, 'An unexpected error occurred while processing the iris image.')
            return render(request, 'iris_auth_app/staff_login.html', context)

    return render(request, 'iris_auth_app/staff_login.html', context)


@login_required(login_url='admin:login')
@require_http_methods(["GET", "POST"])
def staff_register_view(request):
    if not request.user.is_superuser:
        raise PermissionDenied

    form = StaffEnrollmentForm(request.POST if request.method == 'POST' else None)
    context = {'form': form}
    if request.method == 'POST':
        if is_rate_limited(request, action='staff_register'):
            return HttpResponse('Too many attempts. Please try again later.', status=429)
        if not form.is_valid():
            return render(request, 'iris_auth_app/staff_register.html', context)

        account = form.cleaned_data
        username = account['username']
        uploaded_file = request.FILES.get('capture')
        if uploaded_file is None:
            messages.error(request, 'Start the camera and capture the staff member’s iris before enrolling.')
            return render(request, 'iris_auth_app/staff_register.html', context)

        try:
            image = _decode_capture(uploaded_file)
            code, mask = extract_template_from_image(image)
            sec_code, sec_mask = extract_secondary_template_from_image(image)
            facial_features = extract_facial_features(image)
            face_embedding = extract_face_embedding(image)
        except ValidationError as exc:
            messages.error(request, str(exc))
            return render(request, 'iris_auth_app/staff_register.html', context)
        except (cv2.error, ImportError, OSError, TypeError, ValueError, AttributeError):
            logger.exception('Unexpected error while extracting a staff enrollment template.')
            messages.error(request, 'Staff enrollment failed. Please capture a clearer eye image and try again.')
            return render(request, 'iris_auth_app/staff_register.html', context)

        try:
            with transaction.atomic():
                staff_user = IrisUser.objects.create_user(
                    username=username,
                    display_name=account['display_name'],
                    student_id=account['employee_id'] or None,
                    email=account['email'],
                    password=None,
                    is_staff=True,
                    is_superuser=False,
                )
                ensure_iris_template_for_user(
                    staff_user,
                    code,
                    mask,
                    secondary_code_array=sec_code,
                    secondary_mask_array=sec_mask,
                    facial_features_array=facial_features,
                    face_embedding_array=face_embedding,
                )
        except ValidationError as exc:
            messages.error(request, str(exc))
            return render(request, 'iris_auth_app/staff_register.html', context)
        except IntegrityError:
            messages.error(request, 'The username or staff ID is already in use. Please check both fields.')
            return render(request, 'iris_auth_app/staff_register.html', context)
        except (cv2.error, ImportError, OSError, TypeError, ValueError, AttributeError):
            logger.exception('Unexpected error while creating a staff iris account.')
            messages.error(request, 'Staff enrollment failed. No staff account was created.')
            return render(request, 'iris_auth_app/staff_register.html', context)

        messages.success(request, f'Staff account {username} was created and enrolled.')
        return redirect('staff_login')

    return render(request, 'iris_auth_app/staff_register.html', context)


@login_required(login_url='staff_login')
@require_http_methods(["GET", "POST"])
def staff_reenroll_view(request):
    if not request.user.is_staff:
        raise PermissionDenied

    students = IrisUser.objects.filter(is_staff=False, is_superuser=False).order_by('username')

    if request.method == 'POST':
        user_id = request.POST.get('user_id', '').strip()
        student = students.filter(pk=user_id).first()
        if student is None:
            messages.error(request, 'Select a valid student account.')
            return render(request, 'iris_auth_app/staff_reenroll.html', {'students': students})

        try:
            image = _decode_capture(request.FILES.get('capture'))
            code, mask = extract_template_from_image(image)
            sec_code, sec_mask = extract_secondary_template_from_image(image)
            facial_features = extract_facial_features(image)
            face_embedding = extract_face_embedding(image)
            # Note on BUG-023: select_for_update() provides row-level locking on Postgres/MySQL;
            # on SQLite (dev default), atomic() provides database-level transaction locking.
            with transaction.atomic():
                student = IrisUser.objects.select_for_update().get(
                    pk=student.pk,
                    is_staff=False,
                    is_superuser=False,
                )
                ensure_iris_template_for_user(
                    student,
                    code,
                    mask,
                    secondary_code_array=sec_code,
                    secondary_mask_array=sec_mask,
                    facial_features_array=facial_features,
                        face_embedding_array=face_embedding,
                )

            logger.info(f"Staff '{request.user.username}' re-enrolled iris template for student '{student.username}' (id={student.pk}).")
            messages.success(request, f'Iris enrollment updated for {student.display_name or student.username}.')
            return redirect('staff_reenroll')
        except IrisUser.DoesNotExist:
            messages.error(request, 'That student account is no longer available.')
        except ValidationError as exc:
            messages.error(request, str(exc))
        except (cv2.error, ImportError, OSError, TypeError, ValueError, AttributeError):
            logger.exception('Unexpected error while staff re-enrolling an iris template.')
            messages.error(request, 'Re-enrollment failed. The previous template, if any, was not changed.')

    return render(request, 'iris_auth_app/staff_reenroll.html', {'students': students})


def _match_student_login_profile(name, usn, department, semester, section):
    valid_departments = {choice[0] for choice in DEPARTMENT_CHOICES}
    valid_semesters = {choice[0] for choice in SEMESTER_CHOICES}
    valid_sections = {choice[0] for choice in SECTION_CHOICES}

    if (
        not name
        or not usn
        or department not in valid_departments
        or semester not in valid_semesters
        or section not in valid_sections
        or (section == 'B' and department != 'CSE')
    ):
        return None

    return IrisUser.objects.filter(
        display_name__iexact=name,
        student_id__iexact=usn,
        department=department,
        semester=semester,
        section=section,
        is_staff=False,
        is_superuser=False,
        is_active=True,
    ).first()


def _store_student_session_context(request, user):
    request.session['student_name'] = user.display_name
    request.session['student_usn'] = user.student_id
    request.session['student_department'] = user.department
    request.session['student_semester'] = user.semester
    request.session['student_section'] = user.section


@require_http_methods(["GET", "POST"])
def login_view(request):
    form_data = {
        key: request.POST.get(key, '').strip().upper() if key == 'section' else request.POST.get(key, '').strip()
        for key in ('student_name', 'usn', 'department', 'semester', 'section')
    } if request.method == 'POST' else {}
    context = _login_render_context(staff_only=False, form_data=form_data)
    if request.method == 'POST':
        is_ajax = (
            request.headers.get('x-requested-with') == 'XMLHttpRequest'
            or 'application/json' in request.headers.get('accept', '')
            or request.POST.get('ajax') == 'true'
        )

        if not getattr(request, '_rate_limited_checked', False):
            # Budget AJAX live-scans at 60 attempts/60s (max 1/s) and standard POSTs at DEFAULT_RATE_LIMIT_ATTEMPTS (30/60s)
            max_attempts = 60 if is_ajax else None
            if is_rate_limited(request, action='login', max_attempts=max_attempts):
                if is_ajax:
                    resp = JsonResponse(
                        {'status': 'rate_limited', 'message': 'Too many live scan attempts. Pausing briefly...'},
                        status=429,
                    )
                    resp['Retry-After'] = '5'
                    return resp
                resp = HttpResponse('Too many attempts. Please try again later.', status=429)
                resp['Retry-After'] = '5'
                return resp

        identifier = request.POST.get('identifier', '').strip()
        uploaded_file = request.FILES.get('capture')

        # Enforce 1:1 identifier check if configured (BUG-006 / TRD FR-07)
        if getattr(settings, 'IRIS_REQUIRE_1_TO_1_IDENTIFIER', False) and not identifier:
            identifier = form_data['usn']
        if getattr(settings, 'IRIS_REQUIRE_1_TO_1_IDENTIFIER', False) and not identifier:
            msg = 'An account identifier (username or student ID) is required for 1:1 biometric verification.'
            if is_ajax:
                return JsonResponse({'status': 'retry', 'message': msg})
            messages.error(request, msg)
            return render(request, 'iris_auth_app/login.html', context)

        if not context['has_enrolled_accounts']:
            payload = _no_template_payload(staff_only=False)
            if is_ajax:
                return JsonResponse(payload)
            messages.error(request, payload['message'])
            return render(request, 'iris_auth_app/login.html', context)

        profile_user = _match_student_login_profile(
            form_data['student_name'],
            form_data['usn'],
            form_data['department'],
            form_data['semester'],
            form_data['section'],
        )
        if profile_user is None:
            msg = 'Student details do not match the registered profile.'
            if is_ajax:
                return JsonResponse({'status': 'retry', 'message': msg})
            messages.error(request, msg)
            return render(request, 'iris_auth_app/login.html', context)

        try:
            image = _decode_capture(uploaded_file)
            det_info = _get_detection_payload(image) if is_ajax else None
            if identifier:
                user = verify_iris_for_user(identifier, image)
                if (
                    user is not None
                    and user.pk == profile_user.pk
                    and not user.is_staff
                    and not user.is_superuser
                    and user.is_active
                ):
                    login(request, user)
                    _store_student_session_context(request, user)
                    if is_ajax:
                        resp_data = {
                            'status': 'success',
                            'redirect_url': '/dashboard/',
                            'username': user.username,
                            'display_name': user.display_name or user.username,
                        }
                        if det_info:
                            resp_data['detection'] = det_info
                        return JsonResponse(resp_data)
                    messages.success(request, f'Iris verification succeeded for {user.display_name or user.username}.')
                    return redirect('dashboard')

                msg = _iris_login_failure_message('no_match', staff_only=False)
                if is_ajax:
                    resp_data = {'status': 'retry', 'message': msg}
                    if det_info:
                        resp_data['detection'] = det_info
                    return JsonResponse(resp_data)
                messages.error(request, msg)
                return render(request, 'iris_auth_app/login.html', context)

            user, failure_reason = identify_user_from_iris_result(image, staff_only=False)
            logger.warning("[LOGIN_EVAL] ident='%s' matched=%s failure_reason=%s is_ajax=%s", identifier, bool(user), failure_reason, is_ajax)
            if user is not None and user.pk == profile_user.pk:
                logger.debug("Iris scan successfully matched user_id=%s", user.pk)
                login(request, user)
                _store_student_session_context(request, user)
                if is_ajax:
                    resp_data = {
                        'status': 'success',
                        'redirect_url': '/dashboard/',
                        'username': user.username,
                        'display_name': user.display_name or user.username,
                    }
                    if det_info:
                        resp_data['detection'] = det_info
                    return JsonResponse(resp_data)
                messages.success(request, f'Iris verification succeeded for {user.display_name or user.username}.')
                return redirect('dashboard')

            if failure_reason == 'no_templates':
                payload = _no_template_payload(staff_only=False)
                if is_ajax:
                    return JsonResponse(payload)
                messages.error(request, payload['message'])
                return render(request, 'iris_auth_app/login.html', context)
            msg = _iris_login_failure_message(failure_reason, staff_only=False)
            if is_ajax:
                resp_data = {'status': 'retry', 'message': msg}
                if det_info:
                    resp_data['detection'] = det_info
                return JsonResponse(resp_data)
            messages.error(request, msg)
            return render(request, 'iris_auth_app/login.html', context)

        except ValidationError as exc:
            logger.warning("[LOGIN_EXC] %s", exc)
            if is_ajax:
                return JsonResponse({'status': 'retry', 'message': str(exc)})
            messages.error(request, str(exc))
            return render(request, 'iris_auth_app/login.html', context)
        except (cv2.error, ImportError, OSError, TypeError, ValueError, AttributeError):
            logger.exception('Unexpected error while processing an iris login.')
            if is_ajax:
                return JsonResponse({'status': 'retry', 'message': 'Scan processing issue. Retrying...'})
            messages.error(request, 'An unexpected error occurred while processing the iris image.')
            return render(request, 'iris_auth_app/login.html', context)

    return render(request, 'iris_auth_app/login.html', context)


@require_http_methods(["POST"])
def verify_iris(request):
    if is_rate_limited(request, action='verify_iris'):
        resp = HttpResponse('Too many attempts. Please try again later.', status=429)
        resp['Retry-After'] = '5'
        return resp
    request._rate_limited_checked = True
    return login_view(request)


def _has_active_templates(*, staff_only):
    templates = IrisTemplate.objects.filter(
        enrollment_status='active',
        encoding_version=TEMPLATE_ENCODING_VERSION,
        user__is_active=True,
        user__is_staff=staff_only,
    )
    if not staff_only:
        templates = templates.filter(user__is_superuser=False)
    return templates.exists()


def _login_render_context(*, staff_only, form_data=None):
    form_data = form_data or {}
    return {
        'has_enrolled_accounts': _has_active_templates(staff_only=staff_only),
        'form_name': form_data.get('student_name', ''),
        'form_usn': form_data.get('usn', ''),
        'form_department': form_data.get('department', ''),
        'form_semester': form_data.get('semester', ''),
        'form_section': form_data.get('section', ''),
        'department_choices': DEPARTMENT_CHOICES,
        'semester_choices': SEMESTER_CHOICES,
        'section_choices': SECTION_CHOICES,
    }


def _no_template_payload(*, staff_only):
    if staff_only:
        return {
            'status': 'no_templates',
            'message': 'No compatible staff iris templates are enrolled. Ask an administrator to create a staff account.',
        }
    return {
        'status': 'no_templates',
        'message': 'No compatible student iris templates are enrolled. Create an account to enroll your iris.',
        'register_url': '/register/',
    }


def _iris_login_failure_message(reason, *, staff_only):
    if reason == 'no_templates':
        if staff_only:
            return 'No compatible staff iris templates are enrolled. Contact an administrator to enroll staff.'
        return 'No compatible student iris templates are enrolled. Ask authorized staff to re-enroll your iris.'
    if reason == 'ambiguous':
        return 'More than one account matched this iris. Access was denied; contact an administrator.'
    if staff_only:
        return 'Iris not recognized or not authorized. Please try again.'
    return 'Iris not recognized. Please try again.'


# Demo data helpers: the timetable JSON is the single source of subjects. The
# subject list is selected by the logged-in student's department, semester and
# section, then reused by attendance, internal marks and study materials.
TIMETABLE_COLORS = (
    {'bg': '#d4edda', 'fg': '#155724', 'border': '#b7dfbb'},
    {'bg': '#fff3cd', 'fg': '#856404', 'border': '#ffe08a'},
    {'bg': '#cce5ff', 'fg': '#004085', 'border': '#9fcdff'},
    {'bg': '#e2e3e5', 'fg': '#383d41', 'border': '#c6c8ca'},
    {'bg': '#f8d7da', 'fg': '#721c24', 'border': '#f1b0b7'},
    {'bg': '#e7d8f5', 'fg': '#4a235a', 'border': '#d2b4de'},
    {'bg': '#fdebd0', 'fg': '#7e5109', 'border': '#f5cba7'},
)

DEMO_THEORY_ATTENDANCE = ((45, 41), (44, 40), (42, 38), (40, 36), (38, 34), (36, 32))
DEMO_LAB_ATTENDANCE = ((30, 28), (28, 26), (26, 24))


def _student_academic_context(user=None):
    departments = {choice[0] for choice in DEPARTMENT_CHOICES}
    semesters = {choice[0] for choice in SEMESTER_CHOICES}
    sections = {choice[0] for choice in SECTION_CHOICES}

    department = getattr(user, 'department', '') or 'CSE'
    semester = str(getattr(user, 'semester', '') or '5')
    section = getattr(user, 'section', '') or 'A'

    if department not in departments:
        department = 'CSE'
    if semester not in semesters:
        semester = '5'
    if section not in sections or (section == 'B' and department != 'CSE'):
        section = 'A'

    return {
        'department': department,
        'department_label': dict(DEPARTMENT_CHOICES)[department],
        'semester': semester,
        'semester_label': dict(SEMESTER_CHOICES)[semester],
        'section': section,
        'section_label': dict(SECTION_CHOICES)[section],
    }


def _load_timetable_data():
    data_path = os.path.join(settings.BASE_DIR, 'iris_auth_app', 'data', 'timetable.json')
    with open(data_path, 'r', encoding='utf-8-sig') as f:
        return json.load(f)


def _timetable_rows(subjects, section):
    rows = []
    section_offset = 0 if section == 'A' else 3
    for day_index, day in enumerate(('MON', 'TUE', 'WED', 'THU', 'FRI')):
        cells = []
        for period in range(7):
            subject = subjects[(day_index + section_offset + period) % len(subjects)]
            cells.append({'text': subject, 'color_key': subject, 'span': 1})
            if period == 3:
                cells.append({'text': 'LUNCH', 'is_lunch': True})
        rows.append({'day': day, 'cells': cells})
    return rows


def _timetable_payload(user=None):
    data = _load_timetable_data()
    context = _student_academic_context(user)
    key = f"{context['department']}|{context['semester']}|{context['section']}"
    timetables = data.get('timetables', {})
    entry = timetables.get(key) or timetables.get(
        f"{context['department']}|{context['semester']}|A", {}
    )
    subjects = list(entry.get('subjects', []))

    global_colors = data.get('subject_colors', {})
    subject_colors = {
        subject: global_colors.get(subject, TIMETABLE_COLORS[index % len(TIMETABLE_COLORS)])
        for index, subject in enumerate(subjects)
    }

    return {
        'title': entry.get('title', data.get('title', 'Timetable')),
        'subtitle': (
            f"{context['department_label']} | {context['semester_label']} | "
            f"{context['section_label']}"
        ),
        'slots': data.get('slots', []),
        'subject_colors': subject_colors,
        'sections': [{
            'name': context['section'],
            'label': context['section_label'],
            'rows': _timetable_rows(subjects, context['section']) if subjects else [],
        }],
        'academic_context': context,
    }


def _timetable_subjects(user=None):
    """Return the exact subject labels shown on this student's timetable page."""
    subjects = []
    for section in _timetable_payload(user).get('sections', []):
        for row in section.get('rows', []):
            for cell in row.get('cells', []):
                if cell.get('is_lunch'):
                    continue
                subject = (cell.get('color_key') or '').strip()
                if subject and subject not in subjects:
                    subjects.append(subject)
    return sorted(subjects)


def _demo_seed(text):
    return sum((index + 1) * ord(char) for index, char in enumerate(text))


def _demo_attendance_values(subject):
    seed = _demo_seed(subject)
    values = DEMO_LAB_ATTENDANCE if 'Laboratory' in subject else DEMO_THEORY_ATTENDANCE
    return values[seed % len(values)]


def _demo_internal_mark_values(subject):
    seed = _demo_seed(subject)
    return (20 + seed % 5, 20 + (seed // 5) % 5, 17 + (seed // 25) % 3)


def _demo_class_dates(count):
    current = date(2026, 8, 3)
    dates = []
    while len(dates) < count:
        if current.weekday() < 5:
            dates.append(current)
        current += timedelta(days=1)
    return dates


def _demo_absent_indices(total, absent):
    if absent <= 0:
        return set()
    step = max(total // (absent + 1), 1)
    return {min(step * (index + 1), total - 1) for index in range(absent)}


def _ensure_demo_attendance(user):
    staff = IrisUser.objects.filter(is_staff=True).order_by('id').first()
    now = timezone.now()
    entries = []

    for subject in _timetable_subjects(user):
        total, attended = _demo_attendance_values(subject)
        if not total:
            continue

        AttendanceRecord.objects.update_or_create(
            student=user,
            subject=subject,
            defaults={'total_classes': total, 'attended_classes': attended},
        )

        absent_indices = _demo_absent_indices(total, total - attended)
        for index, class_date in enumerate(_demo_class_dates(total)):
            entries.append(AttendanceEntry(
                student=user,
                class_name='',
                subject=subject,
                date=class_date,
                status='absent' if index in absent_indices else 'present',
                marked_by=staff,
                created_at=now,
                updated_at=now,
            ))

    if entries:
        AttendanceEntry.objects.bulk_create(entries, ignore_conflicts=True)


def _student_attendance_rows(user):
    _ensure_demo_attendance(user)
    allowed_subjects = set(_timetable_subjects(user))
    by_subject = {}

    for entry in user.attendance_entries.values('subject', 'status'):
        subject = entry['subject']
        if subject not in allowed_subjects:
            continue
        if subject not in by_subject:
            by_subject[subject] = {'subject': subject, 'total': 0, 'attended': 0, 'absent': 0}
        by_subject[subject]['total'] += 1
        if entry['status'] in AttendanceEntry.CREDITED_STATUSES:
            by_subject[subject]['attended'] += 1
        else:
            by_subject[subject]['absent'] += 1

    records = []
    for subject in sorted(by_subject):
        row = by_subject[subject]
        row['percentage'] = round((row['attended'] / row['total']) * 100, 2) if row['total'] else 0
        records.append(row)

    total_classes = sum(row['total'] for row in records)
    total_attended = sum(row['attended'] for row in records)
    total_absent = sum(row['absent'] for row in records)
    overall = {
        'total': total_classes,
        'attended': total_attended,
        'absent': total_absent,
        'percentage': round((total_attended / total_classes) * 100, 2) if total_classes else 0,
    }
    return records, overall


def _ensure_demo_internal_marks(user):
    now = timezone.now()
    marks = []
    for subject in _timetable_subjects(user):
        ia1, ia2, assignment = _demo_internal_mark_values(subject)
        for exam_type, max_marks, obtained in (
            ('IA1', 25, ia1),
            ('IA2', 25, ia2),
            ('Assignment', 20, assignment),
        ):
            marks.append(InternalMark(
                student=user,
                subject=subject,
                exam_type=exam_type,
                max_marks=max_marks,
                obtained_marks=obtained,
                updated_at=now,
            ))
    if marks:
        InternalMark.objects.bulk_create(marks, ignore_conflicts=True)


def _marks_status(percentage):
    if percentage >= 90:
        return 'Excellent'
    if percentage >= 80:
        return 'Good'
    if percentage >= 70:
        return 'Satisfactory'
    return 'Needs Improvement'


def _student_internal_mark_groups(user):
    _ensure_demo_internal_marks(user)
    marks = list(user.internal_marks.filter(subject__in=_timetable_subjects(user)))
    groups = []
    for subject in sorted({mark.subject for mark in marks}):
        subject_marks = [mark for mark in marks if mark.subject == subject]
        total_obtained = sum(mark.obtained_marks for mark in subject_marks)
        total_max = sum(mark.max_marks for mark in subject_marks)
        percentage = round((total_obtained / total_max) * 100, 1) if total_max else 0
        groups.append({
            'subject': subject,
            'marks': subject_marks,
            'total_obtained': total_obtained,
            'total_max': total_max,
            'percentage': percentage,
            'status': _marks_status(percentage),
        })
    return groups


DEMO_SUBJECT_NOTES = {
    ('Civil Engineering', '1'): {
        'Basic Civil Engineering': ('Related 18CIV14/24 notes (2018 scheme)', 'https://backbencher.club/elements-of-civil-engineering/'),
        'Engineering Chemistry': ('BCHEC102 notes (2022 scheme)', 'https://vtuhub.site/vtu/cv/1st-semester/applied-chemistry-for-civil-engg-stream'),
        'Engineering Physics': ('BPHYC102 notes (2022 scheme)', 'https://vtuadda.com/subject/BPHYC102'),
        'Mathematics-I': ('BMATC101 notes', 'https://vtuadda.com/subject/BMATC101'),
    },
    ('CSE', '5'): {
        'Computer Networks': ('BCS502 notes', 'https://notesforvtu.in/departments/computer-science-and-engineering-cse/2022/semester-5/computer-networks-bcs502'),
        'Software Engineering': ('BCS501 notes', 'https://vtugo.in/notes/cse/5th-sem/software-engineering-project-management-bcs501'),
        'Theory of Computation': ('BCS503 notes', 'https://notesforvtu.in/departments/computer-science-and-engineering-cse/2022/semester-5/theory-of-computation-bcs503'),
    },
    ('Civil Engineering', '5'): {
        'Construction Management': ('BCV501 notes', 'https://vtugo.in/notes/civil/5th-sem/construction-management-and-entrepreneurship-bcv501'),
        'Foundation Engineering': ('Related BCV502 notes', 'https://vtugo.in/notes/civil/5th-sem/geotechnical-engineering-bcv502'),
    },
}


@login_required(login_url='login')
def student_study_materials(request):
    if request.user.is_staff or request.user.is_superuser:
        raise PermissionDenied

    academic_context = _student_academic_context(request.user)
    notes = DEMO_SUBJECT_NOTES.get((academic_context['department'], academic_context['semester']), {})
    material_groups = [
        {
            'subject': subject,
            'notes': notes.get(subject),
        }
        for subject in _timetable_subjects(request.user)
    ]
    return render(request, 'iris_auth_app/student_study_materials.html', {
        'material_groups': material_groups,
        'staff_resources': StudyResource.objects.filter(
            department=academic_context['department'], semester=academic_context['semester'],
        ).defer('file_data'),
        'academic_context': academic_context,
    })


@login_required(login_url='login')
@require_http_methods(['GET'])
def download_study_material(request, pk):
    resources = StudyResource.objects.exclude(filename='')
    if not request.user.is_staff:
        academic_context = _student_academic_context(request.user)
        resources = resources.filter(department=academic_context['department'], semester=academic_context['semester'])
    resource = get_object_or_404(resources, pk=pk)
    return HttpResponse(resource.file_data, content_type='application/octet-stream', headers={
        'Content-Disposition': content_disposition_header(True, resource.filename),
        'Cache-Control': 'private, no-store',
        'X-Content-Type-Options': 'nosniff',
    })


@login_required(login_url='login')
def dashboard(request):
    if request.user.is_staff or request.user.is_superuser:
        raise PermissionDenied

    attendance_records, _ = _student_attendance_rows(request.user)
    return render(request, 'iris_auth_app/dashboard.html', {
        'user': request.user,
        'campus_tasks': student_tasks(request.user),
        'attendance_records': attendance_records,
        'academic_context': _student_academic_context(request.user),
    })


@login_required(login_url='staff_login')
def staff_dashboard(request):
    if not request.user.is_staff:
        raise PermissionDenied
    can_review = _can_review_on_duty(request.user)
    return render(request, 'iris_auth_app/staff_dashboard.html', {
        'can_review_on_duty': can_review,
        'pending_duty': OnDutyRequest.objects.filter(status=OnDutyRequest.Status.PENDING).count() if can_review else 0,
    })


@login_required(login_url='staff_login')
def staff_fees(request):
    if not request.user.is_staff:
        raise PermissionDenied

    from .fees import (
        build_fee_summary,
        ensure_semester_fee_record,
        format_inr,
        get_current_semester,
        load_fee_config,
    )

    config = load_fee_config()
    students = IrisUser.objects.filter(is_staff=False, is_superuser=False).order_by('display_name', 'username')

    semester_filter = (request.GET.get('semester') or '').strip()
    status_filter = (request.GET.get('status') or '').strip()
    try:
        selected_semester = int(semester_filter) if semester_filter else None
    except ValueError:
        selected_semester = None

    all_semesters = set()
    student_rows = []
    for student in students:
        current_semester = get_current_semester(student, config)
        for semester in range(1, current_semester + 1):
            all_semesters.add(semester)

        target_semester = selected_semester or current_semester
        all_semesters.add(target_semester)
        fee_record = ensure_semester_fee_record(student, target_semester)
        summary = build_fee_summary(fee_record)

        if status_filter and status_filter != summary['status']:
            continue

        outstanding = sum(
            build_fee_summary(ensure_semester_fee_record(student, semester))['remaining']
            for semester in range(1, current_semester + 1)
        )
        student_rows.append({
            'student': student,
            'current_semester': current_semester,
            'target_semester': target_semester,
            'fee_record': fee_record,
            'total_fee_display': summary['total_fee_display'],
            'paid_display': summary['paid_display'],
            'remaining_display': summary['remaining_display'],
            'status': summary['status'],
            'status_key': summary['status_key'],
            'due_date': summary['due_date'],
            'total_outstanding': outstanding,
            'total_outstanding_display': format_inr(outstanding),
        })

    # Summary cards use the same records as the visible rows for the selected semester.
    total_expected = sum(row['fee_record'].amount_due for row in student_rows)
    total_collected = sum(row['fee_record'].amount_paid for row in student_rows)
    total_pending = sum(
        max(row['fee_record'].amount_due - row['fee_record'].amount_paid, 0)
        for row in student_rows
    )

    filter_params = {}
    if semester_filter:
        filter_params['semester'] = semester_filter
    if status_filter:
        filter_params['status'] = status_filter
    filter_query = urlencode(filter_params)

    history_student = IrisUser.objects.filter(
        id=request.GET.get('student') or -1,
        is_staff=False,
        is_superuser=False,
    ).first()
    payment_history = []
    if history_student:
        payment_history = PaymentRecord.objects.filter(
            student=history_student
        ).select_related('recorded_by', 'fee_record').order_by('-date', '-id')

    context = {
        'student_rows': student_rows,
        'semester_filter': semester_filter,
        'status_filter': status_filter,
        'filter_query': filter_query,
        'semester_options': sorted(all_semesters),
        'status_options': [choice[0] for choice in FeeRecord.STATUS_CHOICES],
        'payment_history': payment_history,
        'history_student': history_student,
        'summary': {
            'total_students': len(student_rows),
            'total_expected_display': format_inr(total_expected),
            'total_collected_display': format_inr(total_collected),
            'total_pending_display': format_inr(total_pending),
        },
    }
    return render(request, 'iris_auth_app/staff_fees.html', context)


@login_required(login_url='staff_login')
@require_http_methods(["GET"])
def staff_fee_payment_form(request, student_id, semester):
    if not request.user.is_staff:
        raise PermissionDenied

    from .fees import build_fee_summary

    student = get_object_or_404(
        IrisUser, pk=student_id, is_staff=False, is_superuser=False
    )
    fee_record = get_object_or_404(
        FeeRecord, student=student, semester=semester, fee_type='Semester Fee'
    )
    summary = build_fee_summary(fee_record)

    filter_params = {}
    for key in ('semester', 'status'):
        value = (request.GET.get(key) or '').strip()
        if value:
            filter_params[key] = value

    payment_history = PaymentRecord.objects.filter(
        student=student
    ).select_related('recorded_by').order_by('-date', '-id')

    return render(request, 'iris_auth_app/staff_fee_payment_form.html', {
        'student': student,
        'fee_record': fee_record,
        'summary': summary,
        'remaining_amount': summary['remaining'],
        'today': timezone.localdate(),
        'payment_modes': [choice[0] for choice in PaymentRecord.MODE_CHOICES],
        'payment_history': payment_history,
        'filter_query': urlencode(filter_params),
        'filter_semester': filter_params.get('semester', ''),
        'filter_status': filter_params.get('status', ''),
    })


@login_required(login_url='staff_login')
@require_http_methods(["POST"])
def staff_fee_payment_update(request, student_id, semester):
    if not request.user.is_staff:
        raise PermissionDenied

    from django.utils.dateparse import parse_date

    from .fees import format_inr, recalculate_fee_record

    student = get_object_or_404(
        IrisUser, pk=student_id, is_staff=False, is_superuser=False
    )

    filter_params = {}
    for field_name, query_key in (('filter_semester', 'semester'), ('filter_status', 'status')):
        value = (request.POST.get(field_name) or '').strip()
        if value:
            filter_params[query_key] = value

    errors = []
    amount_raw = (request.POST.get('amount') or '').strip()
    date_raw = (request.POST.get('date') or '').strip()
    mode = (request.POST.get('mode') or '').strip()
    receipt_no = (request.POST.get('receipt_no') or '').strip()
    remarks = (request.POST.get('remarks') or '').strip()
    mark_full_requested = bool(request.POST.get('mark_full'))

    try:
        amount = Decimal(amount_raw)
    except (InvalidOperation, TypeError, ValueError):
        amount = None
        if not mark_full_requested:
            errors.append('Enter a valid payment amount.')

    payment_date = parse_date(date_raw) if date_raw else None
    if payment_date is None:
        errors.append('Enter a valid payment date.')
    elif payment_date > timezone.localdate():
        errors.append('Payment date cannot be in the future.')

    if mode not in {choice[0] for choice in PaymentRecord.MODE_CHOICES}:
        errors.append('Choose a valid payment mode.')

    with transaction.atomic():
        fee_record = FeeRecord.objects.select_for_update().get(
            student=student, semester=semester, fee_type='Semester Fee'
        )
        pending = max(fee_record.amount_due - fee_record.amount_paid, Decimal('0'))

        if mark_full_requested:
            amount = pending

        if amount is None or amount <= 0:
            errors.append('Amount must be greater than zero.')
        elif amount > pending:
            errors.append(f'Amount cannot exceed the remaining balance ({format_inr(pending)}).')

        if errors:
            for error in errors:
                messages.error(request, error)
            form_url = reverse(
                'staff_fee_payment_form', args=[student.id, semester]
            )
            if filter_params:
                form_url += '?' + urlencode(filter_params)
            return redirect(form_url)

        PaymentRecord.objects.create(
            student=student,
            fee_record=fee_record,
            semester=semester,
            amount=amount,
            date=payment_date,
            mode=mode,
            receipt_no=receipt_no,
            remarks=remarks,
            recorded_by=request.user,
        )
        recalculate_fee_record(fee_record)

    messages.success(
        request,
        f'Payment of {format_inr(amount)} recorded for {student.display_name or student.username}.',
    )
    redirect_params = dict(filter_params)
    redirect_params['student'] = str(student.id)
    return redirect(reverse('staff_fees') + '?' + urlencode(redirect_params))


@login_required(login_url='staff_login')
@require_http_methods(["GET", "POST"])
def staff_attendance(request):
    if not request.user.is_staff:
        raise PermissionDenied

    from django.utils.dateparse import parse_date

    students = IrisUser.objects.filter(is_staff=False, is_superuser=False).order_by('display_name', 'username')
    class_name = (request.GET.get('class_name') or request.POST.get('class_name') or '').strip()
    subject = (request.GET.get('subject') or request.POST.get('subject') or '').strip()
    date_raw = (request.GET.get('date') or request.POST.get('date') or '').strip()
    selected_date = parse_date(date_raw) if date_raw else None

    existing_classes = (
        AttendanceEntry.objects.exclude(class_name='')
        .order_by('class_name')
        .values_list('class_name', flat=True)
        .distinct()
    )
    existing_subjects = (
        AttendanceEntry.objects.order_by('subject')
        .values_list('subject', flat=True)
        .distinct()
    )

    # Build roster: students enrolled in selected class (by prior attendance) or all students
    roster = list(students)
    if class_name:
        enrolled_ids = list(
            AttendanceEntry.objects.filter(class_name=class_name)
            .values_list('student_id', flat=True)
            .distinct()
        )
        if enrolled_ids:
            roster = list(students.filter(id__in=enrolled_ids))
    existing_entries = {}
    if subject and selected_date:
        for entry in AttendanceEntry.objects.filter(subject=subject, date=selected_date, student__in=roster):
            existing_entries[entry.student_id] = entry

    if request.method == 'POST':
        action = (request.POST.get('action') or 'save').strip()
        errors = []
        if not class_name:
            errors.append('Class is required.')
        if not subject:
            errors.append('Subject is required.')
        if not selected_date:
            errors.append('A valid date is required.')

        if errors:
            for err in errors:
                messages.error(request, err)
        else:
            with transaction.atomic():
                lock_students([student.pk for student in roster])
                approved_ids = approved_on_duty_ids(subject, selected_date, roster)
                for student in roster:
                    status = (request.POST.get(f'status_{student.id}') or '').strip().lower()
                    if status not in ('present', 'absent'):
                        status = AttendanceEntry.STATUS_ABSENT
                    if student.pk in approved_ids:
                        status = AttendanceEntry.STATUS_ON_DUTY
                    AttendanceEntry.objects.update_or_create(
                        student=student,
                        subject=subject,
                        date=selected_date,
                        defaults={'class_name': class_name, 'status': status, 'marked_by': request.user},
                    )
            messages.success(request, f'Attendance saved for {len(roster)} student(s) on {selected_date} ({subject}).')
            return redirect(f"{reverse('staff_attendance')}?class_name={class_name}&subject={subject}&date={selected_date.isoformat()}")

    # Refresh existing entries after potential redirect context
    if subject and selected_date:
        existing_entries = {}
        for entry in AttendanceEntry.objects.filter(subject=subject, date=selected_date, student__in=roster):
            existing_entries[entry.student_id] = entry

    approved_ids = approved_on_duty_ids(subject, selected_date, roster) if subject and selected_date else set()
    student_rows = []
    for student in roster:
        entry = existing_entries.get(student.id)
        student_rows.append({
            'student': student,
            'status': AttendanceEntry.STATUS_ON_DUTY if student.pk in approved_ids else (
                entry.status if entry else AttendanceEntry.STATUS_PRESENT
            ),
            'existing': entry is not None,
        })

    context = {
        'students': students,
        'student_rows': student_rows,
        'class_name': class_name,
        'subject': subject,
        'selected_date': selected_date.isoformat() if selected_date else '',
        'existing_classes': existing_classes,
        'existing_subjects': existing_subjects,
        'is_edit': bool(subject and selected_date and existing_entries),
        'has_selection': bool(subject and selected_date),
    }
    return render(request, 'iris_auth_app/staff_attendance.html', context)


@login_required(login_url='login')
@require_http_methods(['GET', 'POST'])
def student_on_duty(request):
    if request.user.is_staff or request.user.is_superuser:
        raise PermissionDenied
    subjects = set(_timetable_subjects(request.user))
    subjects.update(request.user.attendance_entries.exclude(class_name='').values_list('subject', flat=True))
    form = OnDutyForm(
        sorted(subjects), request.POST if request.method == 'POST' else None, request.FILES or None,
    )
    if form.is_valid():
        values = form.cleaned_data
        try:
            image = _decode_capture(values['photo'])
        except ValidationError:
            form.add_error('photo', 'Upload a readable PNG or JPEG permission photo under 8 MB.')
        else:
            encoded, photo = cv2.imencode('.jpg', image)
            if not encoded:
                form.add_error('photo', 'The photo could not be saved. Try another image.')
            else:
                if submit_request(
                    request.user, subject=values['subject'], date=values['date'], end_date=values['end_date'],
                    reason=values['reason'], photo=photo.tobytes(),
                ):
                    messages.success(request, 'On Duty request submitted for mentor review.')
                    return redirect('student_on_duty')
                form.add_error(None, 'A pending or approved On Duty request already covers this selection.')
    return render(request, 'iris_auth_app/student_on_duty.html', {
        'form': form, 'applications': request.user.on_duty_requests.defer('photo'),
    })


def _can_review_on_duty(user):
    return user.is_staff and user.has_perm('iris_auth_app.review_ondutyrequest')


@login_required(login_url='staff_login')
@require_http_methods(['GET', 'POST'])
def mentor_on_duty(request):
    if not _can_review_on_duty(request.user):
        raise PermissionDenied
    applications = OnDutyRequest.objects.defer('photo').select_related('student', 'reviewer')
    if request.method == 'POST':
        decision = request.POST.get('decision')
        if decision not in (OnDutyRequest.Status.APPROVED, OnDutyRequest.Status.REJECTED):
            return HttpResponseBadRequest('Choose approve or reject.')
        application_id = request.POST.get('application', '')
        if not application_id.isascii() or not application_id.isdecimal() or len(application_id) > 19:
            raise Http404
        application = get_object_or_404(applications, pk=int(application_id))
        if review_request(application, request.user, decision):
            messages.success(request, f'On Duty request {decision}.')
        else:
            messages.info(request, 'This request has already been reviewed.')
        return redirect('mentor_on_duty')
    selected_status = request.GET.get('status', OnDutyRequest.Status.PENDING)
    if selected_status not in OnDutyRequest.Status.values:
        selected_status = OnDutyRequest.Status.PENDING
    totals = dict(applications.order_by().values('status').annotate(total=Count('pk')).values_list('status', 'total'))
    return render(request, 'iris_auth_app/mentor_on_duty.html', {
        'applications': applications.filter(status=selected_status),
        'selected_status': selected_status,
        'filters': [(value, label, totals.get(value, 0)) for value, label in OnDutyRequest.Status.choices],
    })


@login_required(login_url='login')
@require_http_methods(['GET'])
def on_duty_photo(request, pk):
    applications = OnDutyRequest.objects.all()
    if not _can_review_on_duty(request.user):
        applications = applications.filter(student=request.user)
    application = get_object_or_404(applications, pk=pk)
    return HttpResponse(application.photo, content_type='image/jpeg', headers={
        'Cache-Control': 'private, no-store',
        'X-Content-Type-Options': 'nosniff',
    })

@require_http_methods(["POST"])
def logout_view(request):
    logout(request)
    return redirect('home')


@login_required(login_url='login')
def student_attendance(request):
    if request.user.is_staff or request.user.is_superuser:
        raise PermissionDenied

    records, overall = _student_attendance_rows(request.user)
    planner_records = build_planner_records(request.user, records)
    planner = AttendancePlannerForm(planner_records, request.GET or None)
    projection = planner.projection() if planner.is_valid() else None
    return render(request, 'iris_auth_app/student_attendance.html', {
        'records': records,
        'overall': overall,
        'has_planner_records': bool(planner_records),
        'planner': planner,
        'projection': projection,
        'academic_context': _student_academic_context(request.user),
    })


@login_required(login_url='login')
def student_fees(request):
    if request.user.is_staff or request.user.is_superuser:
        raise PermissionDenied
    from .fees import build_semester_rows, load_fee_config
    config = load_fee_config()
    fee_data = build_semester_rows(
        request.user,
        config,
        current_semester=getattr(request.user, 'semester', None),
    )
    return render(
        request,
        'iris_auth_app/student_fees.html',
        {
            'fee_data': fee_data,
            'rows': fee_data['rows'],
        },
    )


@login_required(login_url='login')
def student_timetable(request):
    if request.user.is_staff or request.user.is_superuser:
        raise PermissionDenied

    timetable_data = _timetable_payload(request.user)

    subject_colors = timetable_data.get('subject_colors', {})
    # Ensure fallback color keys used in data exist
    subject_colors.setdefault('LAB', {'bg': '#d1f2eb', 'fg': '#0e6251', 'border': '#a3e4d7'})
    subject_colors.setdefault('NEUTRAL', {'bg': '#f4f6f7', 'fg': '#2c3e50', 'border': '#d5dbdb'})
    subject_colors.setdefault('LUNCH', {'bg': '#fff8e6', 'fg': '#7a5a00', 'border': '#f0d78c'})

    sections = timetable_data.get('sections', [])
    for section in sections:
        for row in section.get('rows', []):
            for cell in row.get('cells', []):
                key = cell.get('color_key', 'NEUTRAL')
                if cell.get('is_lunch'):
                    key = 'LUNCH'
                colors = subject_colors.get(key, subject_colors.get('NEUTRAL'))
                cell['bg'] = colors.get('bg', '#f4f6f7')
                cell['fg'] = colors.get('fg', '#2c3e50')
                cell['border'] = colors.get('border', '#d5dbdb')
                cell['span'] = cell.get('span', 1)

    return render(request, 'iris_auth_app/student_timetable.html', {
        'timetable_title': timetable_data.get('title', 'Timetable'),
        'timetable_subtitle': timetable_data.get('subtitle', ''),
        'slots': timetable_data.get('slots', []),
        'sections': sections,
        'subject_colors': subject_colors,
        'academic_context': timetable_data.get('academic_context'),
    })


@login_required(login_url='login')
@require_http_methods(['GET', 'POST'])
def student_sports(request):
    if request.user.is_staff or request.user.is_superuser:
        raise PermissionDenied

    if request.method == 'POST':
        action = request.POST.get('action')
        if action not in ('join', 'cancel'):
            return HttpResponseBadRequest('Choose join or cancel.')
        raw_id = request.POST.get('trial', '')
        if not raw_id.isascii() or not raw_id.isdecimal() or len(raw_id) > 19:
            raise Http404
        try:
            message, success = change_registration(int(raw_id), request.user, action)
        except SportsTrial.DoesNotExist:
            raise Http404('This trial is no longer available.') from None
        messages.add_message(request, messages.SUCCESS if success else messages.ERROR, message)
        return redirect('student_sports')

    now = campus_now()
    return render(request, 'iris_auth_app/student_sports.html', {
        'cards': list(trial_cards(request.user, _timetable_payload(request.user))),
        'fixtures': [match for match in SportsMatch.objects.filter(date__gte=now.date(), outcome='') if trial_start(match) > now],
        'champions': SportsMatch.objects.filter(is_final=True, outcome__in=(
            SportsMatch.Outcome.HOME, SportsMatch.Outcome.AWAY,
        )).order_by('-date', '-starts_at', '-pk'),
    })


@login_required(login_url='staff_login')
@require_http_methods(['GET', 'POST'])
def staff_sports(request):
    if not request.user.is_staff:
        raise PermissionDenied
    action = request.POST.get('action', 'trial') if request.method == 'POST' else ''
    if action not in ('', 'trial', 'fixture'):
        return HttpResponseBadRequest('Choose a trial or fixture.')
    form = SportsTrialForm(request.POST if action == 'trial' else None)
    fixture_form = SportsFixtureForm(request.POST if action == 'fixture' else None)
    if form.is_valid():
        form.save()
        messages.success(request, 'Sports trial published. Students can now sign up.')
        return redirect('staff_sports')
    if fixture_form.is_valid():
        fixture_form.save()
        messages.success(request, 'Match fixture published.')
        return redirect('staff_sports')
    now = campus_now()
    return render(request, 'iris_auth_app/staff_sports.html', {
        'form': form,
        'fixture_form': fixture_form,
        'matches': [(match, trial_start(match) <= now) for match in SportsMatch.objects.all()],
        'trials': SportsTrial.objects.prefetch_related('registrations__student'),
    })


@login_required(login_url='staff_login')
@require_http_methods(['GET', 'POST'])
def staff_sports_result(request, pk):
    if not request.user.is_staff:
        raise PermissionDenied
    match = get_object_or_404(SportsMatch, pk=pk)
    form = SportsResultForm(request.POST if request.method == 'POST' else None, instance=match)
    if form.is_valid():
        form.save()
        messages.success(request, 'Match result published.')
        return redirect('staff_sports')
    return render(request, 'iris_auth_app/staff_sports_result.html', {'form': form, 'match': match})


@login_required(login_url='login')
def student_week(request):
    if request.user.is_staff or request.user.is_superuser:
        raise PermissionDenied

    return redirect('student_timetable')


@login_required(login_url='login')
@require_http_methods(['GET'])
def student_resource_booking(request):
    if request.user.is_staff or request.user.is_superuser:
        raise PermissionDenied
    return render(request, 'iris_auth_app/resources/student.html', booking_overview(
        request.user, _timetable_payload(request.user),
    ))


@login_required(login_url='login')
def student_assessments(request):
    if request.user.is_staff or request.user.is_superuser:
        raise PermissionDenied
    assessments = request.user.assessments.all()
    return render(request, 'iris_auth_app/student_assessments.html', {'assessments': assessments})


@login_required(login_url='login')
def student_internal_marks(request):
    if request.user.is_staff or request.user.is_superuser:
        raise PermissionDenied
    mark_groups = _student_internal_mark_groups(request.user)
    return render(request, 'iris_auth_app/student_internal_marks.html', {
        'mark_groups': mark_groups,
        'academic_context': _student_academic_context(request.user),
    })
