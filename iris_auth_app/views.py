import collections
import json
import logging
import os
import struct
import threading
import time

import cv2
import numpy as np
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from .models import AttendanceEntry, AttendanceRecord, IrisTemplate, IrisUser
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
    if request.method == 'POST':
        if is_rate_limited(request, action='register'):
            return HttpResponse('Too many attempts. Please try again later.', status=429)

        role = request.POST.get('role', 'student').strip().lower()
        username = request.POST.get('username', '').strip()
        display_name = request.POST.get('display_name', '').strip()
        uploaded_file = request.FILES.get('capture')

        if role not in ['student', 'staff']:
            messages.error(request, 'Please select a valid role (Student or Staff).')
            return render(request, 'iris_auth_app/register.html')

        if role == 'student':
            # Check authorized enrollment policy (BUG-015 / TRD FR-05)
            if not getattr(settings, 'IRIS_ALLOW_OPEN_REGISTRATION', True) and not (request.user.is_authenticated and request.user.is_staff):
                messages.error(request, 'Self-service registration is disabled. Contact staff for authorized enrollment.')
                return render(request, 'iris_auth_app/register.html')

            student_id = request.POST.get('student_id', '').strip()
            if not username or not display_name or not student_id:
                messages.error(request, 'Please complete all account fields.')
                return render(request, 'iris_auth_app/register.html')

            if IrisUser.objects.filter(username__iexact=username).exists():
                messages.error(
                    request,
                    'An account with this username already exists. Do not register it again; ask authorized staff to re-enroll its iris.',
                )
                return render(request, 'iris_auth_app/register.html')

            if IrisUser.objects.filter(student_id__iexact=student_id).exists():
                messages.error(
                    request,
                    'An account with this student ID already exists. Do not register it again; ask authorized staff to re-enroll its iris.',
                )
                return render(request, 'iris_auth_app/register.html')

            if uploaded_file is None:
                messages.error(request, 'Please upload an iris image or capture one with the camera before creating the account.')
                return render(request, 'iris_auth_app/register.html')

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
                return render(request, 'iris_auth_app/register.html')
            except IntegrityError:
                messages.error(request, 'That username or student ID was registered at the same time. Please check the values and try again.')
                return render(request, 'iris_auth_app/register.html')
            except (cv2.error, ImportError, OSError, TypeError, ValueError, AttributeError):
                logger.exception('Unexpected error while enrolling an iris account.')
                messages.error(request, 'Iris enrollment failed. Please capture a clearer eye image and try again.')
                return render(request, 'iris_auth_app/register.html')

        elif role == 'staff':
            if not (request.user.is_authenticated and request.user.is_superuser):
                messages.error(request, 'Only authorized administrators can register staff accounts.')
                return render(request, 'iris_auth_app/register.html')

            email = request.POST.get('email', '').strip()
            employee_id = request.POST.get('employee_id', '').strip()
            department = request.POST.get('department', '').strip()

            if not username or not display_name:
                messages.error(request, 'Please enter the staff username and name.')
                return render(request, 'iris_auth_app/register.html')

            if IrisUser.objects.filter(username__iexact=username).exists():
                messages.error(request, 'That username is already registered.')
                return render(request, 'iris_auth_app/register.html')

            if uploaded_file is None:
                messages.error(request, 'Please upload an iris image or capture one with the camera before creating the account.')
                return render(request, 'iris_auth_app/register.html')

            try:
                image = _decode_capture(uploaded_file)
                code, mask = extract_template_from_image(image)
                sec_code, sec_mask = extract_secondary_template_from_image(image)
                facial_features = extract_facial_features(image)
                face_embedding = extract_face_embedding(image)
            except ValidationError as exc:
                messages.error(request, str(exc))
                return render(request, 'iris_auth_app/register.html')
            except (cv2.error, ImportError, OSError, TypeError, ValueError, AttributeError):
                logger.exception('Unexpected error while extracting a staff enrollment template.')
                messages.error(request, 'Staff enrollment failed. Please capture a clearer eye image and try again.')
                return render(request, 'iris_auth_app/register.html')

            try:
                with transaction.atomic():
                    staff_user = IrisUser.objects.create_user(
                        username=username,
                        display_name=display_name,
                        email=email,
                        password=None,
                        is_staff=True,
                        is_superuser=False,
                    )
                    if employee_id and not staff_user.student_id:
                        staff_user.student_id = employee_id
                        staff_user.save(update_fields=['student_id'])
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
                return render(request, 'iris_auth_app/register.html')
            except IntegrityError:
                messages.error(request, 'That username was registered at the same time. Please choose another username.')
                return render(request, 'iris_auth_app/register.html')
            except (cv2.error, ImportError, OSError, TypeError, ValueError, AttributeError):
                logger.exception('Unexpected error while creating a staff iris account.')
                messages.error(request, 'Staff enrollment failed. No staff account was created.')
                return render(request, 'iris_auth_app/register.html')

            messages.success(request, f'Staff account {username} was created and enrolled.')
            return redirect('staff_login')

    return render(request, 'iris_auth_app/register.html')


@require_http_methods(["GET", "POST"])
def staff_login_view(request):
    context = _login_render_context(staff_only=True)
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

        identifier = request.POST.get('identifier', '').strip()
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


@login_required(login_url='staff_login')
@require_http_methods(["GET", "POST"])
def staff_register_view(request):
    if not request.user.is_superuser:
        raise PermissionDenied

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        display_name = request.POST.get('display_name', '').strip()
        email = request.POST.get('email', '').strip()
        uploaded_file = request.FILES.get('capture')

        if not username or not display_name:
            messages.error(request, 'Please enter the staff username and name.')
            return render(request, 'iris_auth_app/staff_register.html')

        if IrisUser.objects.filter(username__iexact=username).exists():
            messages.error(request, 'That username is already registered.')
            return render(request, 'iris_auth_app/staff_register.html')

        try:
            image = _decode_capture(uploaded_file)
            code, mask = extract_template_from_image(image)
            sec_code, sec_mask = extract_secondary_template_from_image(image)
            facial_features = extract_facial_features(image)
            face_embedding = extract_face_embedding(image)
        except ValidationError as exc:
            messages.error(request, str(exc))
            return render(request, 'iris_auth_app/staff_register.html')
        except (cv2.error, ImportError, OSError, TypeError, ValueError, AttributeError):
            logger.exception('Unexpected error while extracting a staff enrollment template.')
            messages.error(request, 'Staff enrollment failed. Please capture a clearer eye image and try again.')
            return render(request, 'iris_auth_app/staff_register.html')

        try:
            with transaction.atomic():
                staff_user = IrisUser.objects.create_user(
                    username=username,
                    display_name=display_name,
                    email=email,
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
            return render(request, 'iris_auth_app/staff_register.html')
        except IntegrityError:
            messages.error(request, 'That username was registered at the same time. Please choose another username.')
            return render(request, 'iris_auth_app/staff_register.html')
        except (cv2.error, ImportError, OSError, TypeError, ValueError, AttributeError):
            logger.exception('Unexpected error while creating a staff iris account.')
            messages.error(request, 'Staff enrollment failed. No staff account was created.')
            return render(request, 'iris_auth_app/staff_register.html')

        messages.success(request, f'Staff account {username} was created and enrolled.')
        return redirect('staff_login')

    return render(request, 'iris_auth_app/staff_register.html')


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


@require_http_methods(["GET", "POST"])
def login_view(request):
    context = _login_render_context(staff_only=False)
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

        try:
            image = _decode_capture(uploaded_file)
            det_info = _get_detection_payload(image) if is_ajax else None
            if identifier:
                user = verify_iris_for_user(identifier, image)
                if user is not None and not user.is_staff and not user.is_superuser and user.is_active:
                    login(request, user)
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
            if user is not None:
                logger.debug("Iris scan successfully matched user_id=%s", user.pk)
            if user is not None:
                login(request, user)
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


def _login_render_context(*, staff_only):
    return {'has_enrolled_accounts': _has_active_templates(staff_only=staff_only)}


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


@login_required(login_url='login')
def dashboard(request):
    if request.user.is_staff or request.user.is_superuser:
        raise PermissionDenied
    return render(request, 'iris_auth_app/dashboard.html', {'user': request.user})


@login_required(login_url='staff_login')
def staff_dashboard(request):
    if not request.user.is_staff:
        raise PermissionDenied
    return render(request, 'iris_auth_app/staff_dashboard.html', {'user': request.user})


@login_required(login_url='staff_login')
def staff_fees(request):
    if not request.user.is_staff:
        raise PermissionDenied

    from .fees import build_semester_rows, format_inr, load_fee_config

    config = load_fee_config()
    per_semester = int(config.get('perSemester', 100000))
    students = IrisUser.objects.filter(is_staff=False, is_superuser=False).order_by('display_name', 'username')

    semester_filter = (request.GET.get('semester') or '').strip()
    status_filter = (request.GET.get('status') or '').strip()

    # Determine available semesters for filter
    all_semesters = set()
    student_rows = []
    for student in students:
        fd = build_semester_rows(student, config)
        for r in fd['rows']:
            all_semesters.add(r['semester'])
        # pick row for selected semester or current semester
        selected_sem = None
        if semester_filter:
            try:
                selected_sem = int(semester_filter)
            except ValueError:
                selected_sem = None
        target_sem = selected_sem or fd['current_semester']
        target_row = next((r for r in fd['rows'] if r['semester'] == target_sem), None)
        if target_row is None:
            target_row = {
                'semester': target_sem, 'paid_display': format_inr(0), 'remaining_display': format_inr(per_semester),
                'status': 'Pending' if target_sem <= fd['current_semester'] else 'Upcoming', 'status_key': 'pending',
                'paid': 0, 'remaining': per_semester if target_sem <= fd['current_semester'] else 0,
            }
        row = {
            'student': student,
            'current_semester': fd['current_semester'],
            'target_semester': target_sem,
            'paid_display': target_row['paid_display'],
            'remaining_display': target_row['remaining_display'],
            'status': target_row['status'],
            'total_outstanding_display': fd['total_outstanding_display'],
            'total_outstanding': fd['total_outstanding'],
        }
        student_rows.append((row, fd))

    # apply status filter
    if status_filter:
        student_rows = [(r, fd) for (r, fd) in student_rows if r['status'] == status_filter]

    # summary over filtered students (all due semesters)
    total_students = len(student_rows)
    total_expected = 0
    total_collected = 0
    total_pending = 0
    for r, fd in student_rows:
        for sem_row in fd['rows']:
            if sem_row['is_due']:
                total_expected += per_semester
                total_collected += min(sem_row['paid'], per_semester)
                total_pending += sem_row['remaining']

    context = {
        'student_rows': [r for r, _ in student_rows],
        'semester_filter': semester_filter,
        'status_filter': status_filter,
        'semester_options': sorted(all_semesters),
        'status_options': ['Paid', 'Partially Paid', 'Pending', 'Upcoming'],
        'summary': {
            'total_students': total_students,
            'total_expected_display': format_inr(total_expected),
            'total_collected_display': format_inr(total_collected),
            'total_pending_display': format_inr(total_pending),
        },
    }
    return render(request, 'iris_auth_app/staff_fees.html', context)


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
            saved = 0
            for student in roster:
                status = (request.POST.get(f'status_{student.id}') or '').strip().lower()
                if status not in ('present', 'absent'):
                    # default to absent if not marked
                    status = 'absent'
                AttendanceEntry.objects.update_or_create(
                    student=student,
                    subject=subject,
                    date=selected_date,
                    defaults={
                        'class_name': class_name,
                        'status': status,
                        'marked_by': request.user,
                    },
                )
                saved += 1
            messages.success(request, f'Attendance saved for {saved} student(s) on {selected_date} ({subject}).')
            return redirect(f"{reverse('staff_attendance')}?class_name={class_name}&subject={subject}&date={selected_date.isoformat()}")

    # Refresh existing entries after potential redirect context
    if subject and selected_date:
        existing_entries = {}
        for entry in AttendanceEntry.objects.filter(subject=subject, date=selected_date, student__in=roster):
            existing_entries[entry.student_id] = entry

    student_rows = []
    for student in roster:
        entry = existing_entries.get(student.id)
        student_rows.append({
            'student': student,
            'status': entry.status if entry else 'present',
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

@require_http_methods(["POST"])
def logout_view(request):
    logout(request)
    return redirect('home')


@login_required(login_url='login')
def student_attendance(request):
    if request.user.is_staff or request.user.is_superuser:
        raise PermissionDenied

    entries = request.user.attendance_entries.all().values('subject', 'status')
    by_subject = {}
    for e in entries:
        subject = e['subject']
        if subject not in by_subject:
            by_subject[subject] = {'subject': subject, 'total': 0, 'attended': 0, 'absent': 0}
        by_subject[subject]['total'] += 1
        if e['status'] == 'present':
            by_subject[subject]['attended'] += 1
        else:
            by_subject[subject]['absent'] += 1

    records = []
    for subject in sorted(by_subject.keys()):
        row = by_subject[subject]
        total = row['total']
        attended = row['attended']
        row['percentage'] = round((attended / total) * 100, 2) if total else 0
        records.append(row)

    return render(request, 'iris_auth_app/student_attendance.html', {'records': records})


@login_required(login_url='login')
def student_fees(request):
    if request.user.is_staff or request.user.is_superuser:
        raise PermissionDenied
    from .fees import build_semester_rows, load_fee_config
    config = load_fee_config()
    fee_data = build_semester_rows(request.user, config)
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

    data_path = os.path.join(settings.BASE_DIR, 'iris_auth_app', 'data', 'timetable.json')
    with open(data_path, 'r', encoding='utf-8-sig') as f:
        timetable_data = json.load(f)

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
    })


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
    marks = request.user.internal_marks.all()
    return render(request, 'iris_auth_app/student_internal_marks.html', {'marks': marks})
