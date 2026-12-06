import numpy as np
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models


DEPARTMENT_CHOICES = (
    ('CSE', 'CSE'),
    ('Civil Engineering', 'Civil Engineering'),
    ('Mechanical Engineering', 'Mechanical Engineering'),
    ('Electronics and Communication Engineering (ECE)', 'Electronics and Communication Engineering (ECE)'),
    ('Biotechnology', 'Biotechnology'),
    ('Internet of Things (IoT)', 'Internet of Things (IoT)'),
    ('Artificial Intelligence / AI-ML', 'Artificial Intelligence / AI-ML'),
)

SEMESTER_CHOICES = (
    ('1', '1st Semester'),
    ('2', '2nd Semester'),
    ('3', '3rd Semester'),
    ('4', '4th Semester'),
    ('5', '5th Semester'),
    ('6', '6th Semester'),
    ('7', '7th Semester'),
    ('8', '8th Semester'),
)

SECTION_CHOICES = (
    ('A', 'Section A'),
    ('B', 'Section B'),
)


class IrisUser(AbstractUser):
    display_name = models.CharField(max_length=120, blank=True)
    student_id = models.CharField(max_length=64, unique=True, blank=True, null=True)
    department = models.CharField(max_length=96, choices=DEPARTMENT_CHOICES, default='CSE')
    semester = models.CharField(max_length=2, choices=SEMESTER_CHOICES, default='5')
    section = models.CharField(max_length=1, choices=SECTION_CHOICES, default='A')
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.display_name:
            self.display_name = self.get_full_name() or self.username
        super().save(*args, **kwargs)


class AttendanceRecord(models.Model):
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='attendance_records',
    )
    subject = models.CharField(max_length=120)
    total_classes = models.PositiveIntegerField(default=0)
    attended_classes = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [('student', 'subject')]
        ordering = ['subject']

    def attendance_percentage(self):
        if self.total_classes == 0:
            return 0.0
        return round((self.attended_classes / self.total_classes) * 100.0, 2)

    def __str__(self):
        return f'{self.student.username} - {self.subject}: {self.attended_classes}/{self.total_classes}'


class AttendanceEntry(models.Model):
    STATUS_PRESENT = 'present'
    STATUS_ABSENT = 'absent'
    STATUS_ON_DUTY = 'on_duty'
    CREDITED_STATUSES = (STATUS_PRESENT, STATUS_ON_DUTY)
    STATUS_CHOICES = [
        (STATUS_PRESENT, 'Present'),
        (STATUS_ABSENT, 'Absent'),
        (STATUS_ON_DUTY, 'On Duty'),
    ]

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='attendance_entries',
    )
    class_name = models.CharField(max_length=120, blank=True)
    subject = models.CharField(max_length=120)
    date = models.DateField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)
    marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='marked_attendance_entries',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [('student', 'subject', 'date')]
        ordering = ['-date', 'subject', 'student__username']

    def __str__(self):
        return f'{self.student.username} - {self.subject} - {self.date} - {self.status}'


class OnDutyRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='on_duty_requests')
    subject = models.CharField(max_length=120, blank=True)
    date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    reason = models.CharField(max_length=500)
    photo = models.BinaryField()
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PENDING)
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='reviewed_on_duty_requests',
    )

    class Meta:
        ordering = ('-submitted_at', '-pk')
        permissions = [('review_ondutyrequest', 'Can review student On Duty requests')]
        constraints = [
            models.CheckConstraint(
                check=(models.Q(end_date__isnull=True) & ~models.Q(subject=''))
                | models.Q(end_date__isnull=False, end_date__gte=models.F('date'), subject=''),
                name='valid_on_duty_scope_and_dates',
            ),
            models.UniqueConstraint(
                fields=('student', 'subject', 'date'), condition=models.Q(status__in=('pending', 'approved')),
                name='unique_active_on_duty_request',
            ),
        ]

    @property
    def scope_label(self):
        return 'All periods' if self.end_date else self.subject


class FeeRecord(models.Model):
    STATUS_PAID = 'Paid'
    STATUS_PARTIAL = 'Partial'
    STATUS_PENDING = 'Pending'
    STATUS_OVERDUE = 'Overdue'
    STATUS_CHOICES = [
        (STATUS_PAID, 'Paid'),
        (STATUS_PARTIAL, 'Partial'),
        (STATUS_PENDING, 'Pending'),
        (STATUS_OVERDUE, 'Overdue'),
    ]

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='fee_records',
    )
    semester = models.PositiveIntegerField(blank=True, null=True)
    fee_type = models.CharField(max_length=120)
    amount_due = models.DecimalField(max_digits=10, decimal_places=2)
    amount_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    due_date = models.DateField(blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [('student', 'semester', 'fee_type')]
        ordering = ['semester', 'fee_type']

    def outstanding_balance(self):
        balance = self.amount_due - self.amount_paid
        if balance < 0:
            balance = 0
        return balance

    def __str__(self):
        label = f'{self.student.username} - {self.fee_type}'
        if self.semester:
            label += f' (Sem {self.semester})'
        return f'{label}: {self.amount_paid}/{self.amount_due}'


class PaymentRecord(models.Model):
    MODE_CASH = 'Cash'
    MODE_UPI = 'UPI'
    MODE_CARD = 'Card'
    MODE_BANK_TRANSFER = 'Bank Transfer'
    MODE_CHOICES = [
        (MODE_CASH, 'Cash'),
        (MODE_UPI, 'UPI'),
        (MODE_CARD, 'Card'),
        (MODE_BANK_TRANSFER, 'Bank Transfer'),
    ]

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='fee_payments',
    )
    fee_record = models.ForeignKey(
        FeeRecord,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='payments',
    )
    semester = models.PositiveIntegerField()
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    date = models.DateField()
    mode = models.CharField(max_length=20, choices=MODE_CHOICES, default=MODE_CASH)
    receipt_no = models.CharField(max_length=80, blank=True)
    remarks = models.TextField(blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='recorded_fee_payments',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-id']

    def __str__(self):
        receipt = f' ({self.receipt_no})' if self.receipt_no else ''
        return f'{self.student.username} - Sem {self.semester} - {self.amount}{receipt}'


class TimetableEntry(models.Model):
    DAY_CHOICES = [
        ('Mon', 'Monday'),
        ('Tue', 'Tuesday'),
        ('Wed', 'Wednesday'),
        ('Thu', 'Thursday'),
        ('Fri', 'Friday'),
        ('Sat', 'Saturday'),
    ]

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='timetable_entries',
    )
    day = models.CharField(max_length=3, choices=DAY_CHOICES)
    start_time = models.TimeField()
    end_time = models.TimeField()
    subject = models.CharField(max_length=120)
    room = models.CharField(max_length=64, blank=True)
    faculty = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ['day', 'start_time']

    def __str__(self):
        return f'{self.student.username} - {self.day} {self.start_time} {self.subject}'


class SportsTrial(models.Model):
    sport = models.CharField(max_length=100)
    venue = models.CharField(max_length=160)
    date = models.DateField()
    starts_at = models.TimeField('start time (IST)')
    ends_at = models.TimeField('end time (IST)')
    signup_deadline = models.DateField('sign-up deadline (IST)')
    capacity = models.PositiveIntegerField()
    beginners_welcome = models.BooleanField(default=False)
    eligibility = models.CharField(max_length=240, default='Open to all students')

    class Meta:
        ordering = ('date', 'starts_at', 'pk')
        constraints = [
            models.CheckConstraint(check=models.Q(capacity__gt=0), name='sports_trial_positive_capacity'),
            models.CheckConstraint(check=models.Q(ends_at__gt=models.F('starts_at')), name='sports_trial_time_order'),
            models.CheckConstraint(check=models.Q(signup_deadline__lte=models.F('date')), name='sports_trial_deadline_order'),
        ]

    def clean(self):
        super().clean()
        if self.pk and self.capacity is not None and self.registrations.count() > self.capacity:
            raise ValidationError({'capacity': 'Capacity must cover all confirmed registrations.'})

    def __str__(self):
        return f'{self.sport} · {self.date}'


class SportsRegistration(models.Model):
    trial = models.ForeignKey(SportsTrial, on_delete=models.CASCADE, related_name='registrations')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    registered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=('trial', 'student'), name='sports_trial_unique_student'),
        ]


class SportsMatch(models.Model):
    class Outcome(models.TextChoices):
        HOME = 'home', 'First team wins'
        AWAY = 'away', 'Second team wins'
        DRAW = 'draw', 'Draw'

    sport = models.CharField(max_length=100)
    event = models.CharField('event or tournament', max_length=140)
    team_one = models.CharField('first team', max_length=100)
    team_two = models.CharField('second team', max_length=100)
    venue = models.CharField(max_length=160)
    date = models.DateField()
    starts_at = models.TimeField('start time (IST)')
    is_final = models.BooleanField('championship final', default=False)
    outcome = models.CharField(max_length=4, choices=Outcome.choices, blank=True)
    score = models.CharField(max_length=80, blank=True)

    class Meta:
        ordering = ('date', 'starts_at', 'pk')

    @property
    def winner(self):
        return {self.Outcome.HOME: self.team_one, self.Outcome.AWAY: self.team_two}.get(self.outcome, '')

    def clean(self):
        super().clean()
        if self.team_one.strip().casefold() == self.team_two.strip().casefold():
            raise ValidationError({'team_two': 'Choose a different team.'})
        if self.is_final and self.outcome == self.Outcome.DRAW:
            raise ValidationError({'outcome': 'A championship final needs a winning team.'})


class AptitudeQuiz(models.Model):
    title = models.CharField(max_length=140)
    opens_at = models.DateTimeField()
    closes_at = models.DateTimeField()
    duration_minutes = models.PositiveSmallIntegerField()
    published_week = models.DateField(null=True, unique=True, editable=False)

    class Meta:
        ordering = ('-opens_at', '-pk')

    def clean(self):
        super().clean()
        if self.opens_at and self.closes_at and self.opens_at >= self.closes_at:
            raise ValidationError({'closes_at': 'The deadline must be after the opening time.'})
        if self.duration_minutes is not None and not 1 <= self.duration_minutes <= 180:
            raise ValidationError({'duration_minutes': 'Enter a duration from 1 to 180 minutes.'})


class AptitudeQuestion(models.Model):
    OPTIONS = [(number, f'Option {number}') for number in range(1, 5)]
    quiz = models.ForeignKey(AptitudeQuiz, on_delete=models.CASCADE, related_name='questions')
    topic = models.CharField(max_length=80)
    prompt = models.TextField(max_length=1200)
    option_1 = models.CharField(max_length=260)
    option_2 = models.CharField(max_length=260)
    option_3 = models.CharField(max_length=260)
    option_4 = models.CharField(max_length=260)
    correct_option = models.PositiveSmallIntegerField(choices=OPTIONS)
    explanation = models.TextField(max_length=1600)

    class Meta:
        ordering = ('pk',)

    @property
    def options(self):
        return ((1, self.option_1), (2, self.option_2), (3, self.option_3), (4, self.option_4))


class AptitudeAttempt(models.Model):
    quiz = models.ForeignKey(AptitudeQuiz, on_delete=models.CASCADE, related_name='attempts')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    started_at = models.DateTimeField()
    submitted_at = models.DateTimeField(null=True)
    answers = models.JSONField(default=dict)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=('quiz', 'student'), name='one_aptitude_attempt_per_quiz'),
        ]


class InternshipPost(models.Model):
    class Mode(models.TextChoices):
        ONSITE = 'onsite', 'On-site'
        REMOTE = 'remote', 'Remote'
        HYBRID = 'hybrid', 'Hybrid'

    title = models.CharField(max_length=140)
    company = models.CharField(max_length=140)
    location = models.CharField(max_length=140, blank=True)
    mode = models.CharField(max_length=8, choices=Mode.choices)
    eligibility = models.CharField(max_length=300)
    deadline = models.DateField()
    apply_url = models.URLField(max_length=1000)
    is_open = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('deadline', 'pk')

    def clean(self):
        super().clean()
        if self.apply_url and not self.apply_url.lower().startswith('https://'):
            raise ValidationError({'apply_url': 'Enter an HTTPS application link.'})

    @property
    def source(self):
        from urllib.parse import urlsplit

        host = urlsplit(self.apply_url).hostname or ''
        if host == 'linkedin.com' or host.endswith('.linkedin.com'):
            return 'LinkedIn'
        if host == 'indeed.com' or host.endswith('.indeed.com'):
            return 'Indeed'
        return 'Employer site'


class InternshipBookmark(models.Model):
    class Status(models.TextChoices):
        SAVED = 'saved', 'Saved'
        APPLIED = 'applied', 'Applied'

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    internship = models.ForeignKey(InternshipPost, on_delete=models.CASCADE, related_name='bookmarks')
    status = models.CharField(max_length=7, choices=Status.choices, default=Status.SAVED)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=('student', 'internship'), name='one_internship_bookmark'),
        ]


class ExamSession(models.Model):
    subject_code = models.CharField(max_length=32)
    subject = models.CharField(max_length=140)
    date = models.DateField()
    reports_at = models.TimeField('Reporting time (IST)')
    starts_at = models.TimeField('Exam start (IST)')
    instructions = models.TextField(max_length=1000, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ('date', 'starts_at', 'pk')
        permissions = [('manage_exam_seating', 'Can manage exam seating plans')]
        constraints = [
            models.CheckConstraint(check=models.Q(reports_at__lte=models.F('starts_at')), name='exam_report_before_start'),
        ]

    def clean(self):
        super().clean()
        if self.reports_at and self.starts_at and self.reports_at > self.starts_at:
            raise ValidationError({'reports_at': 'Reporting time must be at or before the exam start.'})


class ExamSeat(models.Model):
    exam = models.ForeignKey(ExamSession, on_delete=models.CASCADE, related_name='seats')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='exam_seats')
    room = models.CharField(max_length=140)
    seat = models.CharField(max_length=30)
    room_changed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=('exam', 'student'), name='one_exam_seat_per_student'),
            models.UniqueConstraint(fields=('exam', 'room', 'seat'), name='one_student_per_exam_seat'),
        ]


class CampusResource(models.Model):
    name = models.CharField(max_length=120, unique=True)
    location = models.CharField(max_length=140)
    description = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ('name',)

    def __str__(self):
        return self.name


class ResourceSlot(models.Model):
    resource = models.ForeignKey(CampusResource, on_delete=models.CASCADE, related_name='slots')
    date = models.DateField()
    starts_at = models.TimeField('Start time (IST)')
    ends_at = models.TimeField('End time (IST)')
    blocked = models.BooleanField(default=False)

    class Meta:
        ordering = ('date', 'starts_at', 'pk')
        indexes = [models.Index(fields=('resource', 'date'), name='resource_slot_resource_date')]
        constraints = [
            models.CheckConstraint(check=models.Q(ends_at__gt=models.F('starts_at')), name='resource_slot_time_order'),
        ]

    def clean(self):
        super().clean()
        if self.starts_at and self.ends_at and self.starts_at >= self.ends_at:
            raise ValidationError({'ends_at': 'The end time must be after the start time.'})


class ResourceBooking(models.Model):
    slot = models.ForeignKey(ResourceSlot, on_delete=models.CASCADE, related_name='bookings')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='resource_bookings')
    booked_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=('slot',), condition=models.Q(cancelled_at__isnull=True), name='one_active_resource_booking',
            ),
        ]


class DocumentRequest(models.Model):
    class Kind(models.TextChoices):
        CLASS_10 = 'class_10', 'Class 10 certificate or marks card copy'
        CLASS_12 = 'class_12', 'Class 12 certificate or marks card copy'
        BONAFIDE = 'bonafide', 'Bonafide certificate'
        STUDY = 'study', 'Study certificate'
        FEE = 'fee', 'College fee statement'
        PERMISSION = 'permission', 'College permission letter'
        LOAN = 'loan', 'Education loan bonafide letter'
        HOSTEL_RESIDENCE = 'hostel_residence', 'Hostel residence certificate'
        HOSTEL_FEE = 'hostel_fee', 'Hostel fee receipt or statement'
        HOSTEL_ROOM = 'hostel_room', 'Hostel room allotment letter copy'

    class Status(models.TextChoices):
        SUBMITTED = 'submitted', 'Submitted'
        ASSIGNED = 'assigned', 'Assigned'
        PROCESSING = 'processing', 'In progress'
        NEEDS_INFO = 'needs_info', 'Needs information'
        READY = 'ready', 'Ready'
        DECLINED = 'declined', 'Declined'

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='document_requests')
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_documents',
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    purpose = models.CharField(max_length=240)
    details = models.TextField(max_length=1500, blank=True)
    institution = models.CharField('bank or institution', max_length=160, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SUBMITTED)
    delivery_note = models.TextField(max_length=1000, blank=True)
    filename = models.CharField(max_length=255, blank=True)
    file_data = models.BinaryField(default=bytes, blank=True)
    history = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-created_at', '-pk')


class StudyResource(models.Model):
    department = models.CharField(max_length=96, choices=DEPARTMENT_CHOICES)
    semester = models.CharField(max_length=2, choices=SEMESTER_CHOICES)
    subject = models.CharField(max_length=120)
    title = models.CharField(max_length=180)
    url = models.URLField(max_length=1000, blank=True)
    filename = models.CharField(max_length=255, blank=True)
    file_data = models.BinaryField(blank=True, default=bytes)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('subject', '-created_at')
        indexes = [models.Index(fields=('department', 'semester'), name='study_resource_department_sem')]


class Assessment(models.Model):
    TYPE_CHOICES = [
        ('Assignment', 'Assignment'),
        ('Project', 'Project'),
        ('Lab', 'Lab'),
        ('Quiz', 'Quiz'),
    ]

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='assessments',
    )
    title = models.CharField(max_length=200)
    subject = models.CharField(max_length=120)
    assessment_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    due_date = models.DateField(blank=True, null=True)
    description = models.TextField(blank=True)
    submitted = models.BooleanField(default=False)

    class Meta:
        ordering = ['due_date', 'subject']

    def __str__(self):
        return f'{self.student.username} - {self.title} ({self.assessment_type})'


class InternalMark(models.Model):
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='internal_marks',
    )
    subject = models.CharField(max_length=120)
    exam_type = models.CharField(max_length=80, default='Internal')
    max_marks = models.PositiveIntegerField(default=100)
    obtained_marks = models.FloatField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [('student', 'subject', 'exam_type')]
        ordering = ['subject', 'exam_type']

    def percentage(self):
        if self.max_marks == 0:
            return 0.0
        return round((self.obtained_marks / self.max_marks) * 100.0, 2)

    def __str__(self):
        return f'{self.student.username} - {self.subject} {self.exam_type}: {self.obtained_marks}/{self.max_marks}'


class IrisTemplate(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='iris_template',
    )
    code = models.BinaryField(help_text='Serialized iris code bytes.')
    mask = models.BinaryField(help_text='Serialized valid-mask bytes.')
    secondary_code = models.BinaryField(
        null=True,
        blank=True,
        help_text='Serialized secondary eye code bytes (for dual-eye enrollment).',
    )
    secondary_mask = models.BinaryField(
        null=True,
        blank=True,
        help_text='Serialized secondary eye valid-mask bytes (for dual-eye enrollment).',
    )
    code_shape = models.CharField(max_length=32, default='256,512')
    code_dtype = models.CharField(max_length=16, default='uint8')
    mask_shape = models.CharField(max_length=32, default='256,512')
    mask_dtype = models.CharField(max_length=16, default='uint8')
    encoding_version = models.CharField(max_length=64, default='gabor-eye-crop-v2')
    facial_features = models.BinaryField(
        null=True,
        blank=True,
        help_text='Serialized facial and periocular feature descriptor bytes for multi-feature fusion.',
    )
    face_embedding = models.BinaryField(
        null=True,
        blank=True,
        help_text='Serialized 128-D SFace face embedding used as a second-factor login assist.',
    )
    enrollment_status = models.CharField(
        max_length=20,
        choices=[('pending', 'Pending'), ('active', 'Active'), ('rejected', 'Rejected')],
        default='pending',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @staticmethod
    def _parse_shape(shape_value):
        if not shape_value:
            return ()
        normalized_shape = str(shape_value).strip().strip('()[]')
        try:
            return tuple(int(part.strip()) for part in normalized_shape.split(',') if part.strip())
        except (ValueError, TypeError) as exc:
            raise ValidationError(f'Invalid template shape format: {shape_value}') from exc

    @staticmethod
    def serialize_array(array):
        arr = np.asarray(array, dtype=np.uint8)
        return arr.tobytes(), arr.shape, arr.dtype.name

    @classmethod
    def deserialize_array(cls, payload, shape_value, dtype_name):
        ALLOWED_DTYPES = {'uint8', 'int8'}
        if dtype_name not in ALLOWED_DTYPES:
            raise ValidationError(f'Unsupported array dtype: {dtype_name}')
        if payload in (None, b''):
            raise ValidationError('Template payload is empty.')
        shape = cls._parse_shape(shape_value)
        if not shape:
            raise ValidationError('Template shape is missing.')
        try:
            array = np.frombuffer(payload, dtype=np.dtype(dtype_name)).reshape(shape)
        except (TypeError, ValueError, AttributeError):
            raise ValidationError('Template payload does not match the saved shape or dtype.')
        return array

    @classmethod
    def create_for_user(
        cls,
        user,
        code_array,
        mask_array,
        *,
        secondary_code_array=None,
        secondary_mask_array=None,
        facial_features_array=None,
        face_embedding_array=None,
        encoding_version='gabor-eye-crop-v2',
    ):
        code_bytes, code_shape, code_dtype = cls.serialize_array(code_array)
        mask_bytes, mask_shape, mask_dtype = cls.serialize_array(mask_array)

        sec_code_bytes = None
        sec_mask_bytes = None
        if secondary_code_array is not None and secondary_mask_array is not None:
            sec_code_bytes, _, _ = cls.serialize_array(secondary_code_array)
            sec_mask_bytes, _, _ = cls.serialize_array(secondary_mask_array)

        facial_bytes = None
        if facial_features_array is not None:
            facial_arr = np.asarray(facial_features_array, dtype=np.float32)
            facial_bytes = facial_arr.tobytes()

        face_embedding_bytes = None
        if face_embedding_array is not None:
            face_embedding = np.asarray(face_embedding_array, dtype=np.float32).flatten()
            if face_embedding.size != 128:
                raise ValidationError('The face embedding must contain 128 values.')
            face_embedding_bytes = face_embedding.tobytes()

        return cls.objects.create(
            user=user,
            code=code_bytes,
            mask=mask_bytes,
            secondary_code=sec_code_bytes,
            secondary_mask=sec_mask_bytes,
            facial_features=facial_bytes,
            face_embedding=face_embedding_bytes,
            code_shape=','.join(str(dim) for dim in code_shape),
            code_dtype=code_dtype,
            mask_shape=','.join(str(dim) for dim in mask_shape),
            mask_dtype=mask_dtype,
            encoding_version=encoding_version,
            enrollment_status='active',
        )

    def get_facial_features(self):
        """
        Returns deserialized facial & periocular feature vector (np.float32) if present, or None.
        """
        if not self.facial_features:
            return None
        try:
            return np.frombuffer(self.facial_features, dtype=np.float32)
        except Exception:
            return None

    def get_face_embedding(self):
        """Return the deserialized 128-D SFace embedding, or None."""
        if not self.face_embedding:
            return None
        try:
            embedding = np.frombuffer(self.face_embedding, dtype=np.float32)
        except Exception:
            return None
        return embedding if embedding.size == 128 else None

    def validate_template(self):
        if not self.code or not self.mask:
            raise ValidationError('Template data is missing.')

        code = self.deserialize_array(self.code, self.code_shape, self.code_dtype)
        mask = self.deserialize_array(self.mask, self.mask_shape, self.mask_dtype)

        if code.shape != self._parse_shape(self.code_shape):
            raise ValidationError('Stored code shape does not match the saved metadata.')
        if mask.shape != self._parse_shape(self.mask_shape):
            raise ValidationError('Stored mask shape does not match the saved metadata.')
        if code.dtype.name != self.code_dtype or mask.dtype.name != self.mask_dtype:
            raise ValidationError('Stored array dtype does not match the metadata.')

        if code.size == 0 or mask.size == 0:
            raise ValidationError('Template arrays cannot be empty.')

        return code, mask

    def get_all_templates(self):
        """
        Returns a list of (code, mask) tuples for all enrolled eyes for this user.
        Always includes the primary eye template, and includes the secondary eye if present.
        """
        primary_code, primary_mask = self.validate_template()
        results = [(primary_code, primary_mask)]
        if self.secondary_code and self.secondary_mask:
            try:
                sec_code = self.deserialize_array(self.secondary_code, self.code_shape, self.code_dtype)
                sec_mask = self.deserialize_array(self.secondary_mask, self.mask_shape, self.mask_dtype)
                if (
                    sec_code.shape == primary_code.shape
                    and sec_mask.shape == primary_mask.shape
                    and sec_mask.any()
                ):
                    results.append((sec_code, sec_mask))
            except (ValidationError, ValueError, TypeError):
                pass
        return results

    def __str__(self):
        return f'Iris template for {self.user.username}'
