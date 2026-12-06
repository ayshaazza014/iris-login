from datetime import datetime, timedelta
from itertools import islice

from django.db.models import Count, Exists, F, OuterRef, Q
from django.urls import reverse

from .examinations import published_student_seats
from .models import AptitudeAttempt, AptitudeQuiz, DocumentRequest, OnDutyRequest, SportsRegistration, SportsTrial
from .sports import campus_now, trial_start


def student_tasks(student):
    now = campus_now()
    today = now.date()
    soon = now + timedelta(days=3)
    tasks = []

    def add(label, title, url, detail=''):
        tasks.append({'label': label, 'title': title, 'url': url, 'detail': detail})

    documents = student.document_requests.only('kind', 'status', 'filename')
    for item in documents.filter(status=DocumentRequest.Status.NEEDS_INFO)[:3]:
        add('Needs your reply', item.get_kind_display(), reverse('document_detail', args=[item.pk]))
    for item in documents.filter(status=DocumentRequest.Status.READY)[:3]:
        label = 'Ready to download' if item.filename else 'Ready for collection'
        add(label, item.get_kind_display(), reverse('document_detail', args=[item.pk]))

    upcoming = published_student_seats(student).filter(
        Q(exam__date__gt=today) | Q(exam__date=today, exam__starts_at__gte=now.time()),
    ).first()
    if upcoming:
        exam = upcoming.exam
        reporting = datetime.combine(exam.date, exam.reports_at)
        add('Next exam · View room and seat', exam.subject, reverse('student_examinations') + f'#exam-{exam.pk}',
            reporting.strftime('Report %d %b, %H:%M IST'))

    approved = student.on_duty_requests.filter(
        status=OnDutyRequest.Status.APPROVED, reviewed_at__gte=now - timedelta(days=7),
    ).order_by('-reviewed_at').only('subject', 'date', 'end_date')
    for item in approved[:3]:
        dates = item.date.strftime('%d %b')
        if item.end_date and item.end_date != item.date:
            dates += f' – {item.end_date:%d %b}'
        add('On Duty approved', item.scope_label, reverse('student_attendance'), dates)

    assessments = student.assessments.filter(submitted=False, due_date__lte=soon.date()).order_by('due_date', 'pk')
    for assessment in assessments[:3]:
        label = 'Overdue assessment' if assessment.due_date < today else 'Assessment due soon'
        add(label, assessment.title, reverse('student_assessments'), assessment.due_date.strftime('%d %b'))

    quizzes = AptitudeQuiz.objects.filter(
        opens_at__lte=now, closes_at__gt=now, closes_at__lte=soon, published_week__isnull=False,
    ).order_by('closes_at', 'pk')
    attempts = {attempt.quiz_id: attempt for attempt in AptitudeAttempt.objects.filter(student=student, quiz__in=quizzes)}
    for quiz in quizzes:
        attempt = attempts.get(quiz.pk)
        deadline = min(quiz.closes_at, attempt.started_at + timedelta(minutes=quiz.duration_minutes)) if attempt else quiz.closes_at
        if attempt and (attempt.submitted_at or deadline <= now):
            continue
        add(
            'Quiz closes soon', quiz.title, reverse('placement_take_quiz', args=[quiz.pk]),
            deadline.astimezone(now.tzinfo).strftime('%d %b, %H:%M IST'),
        )

    registrations = SportsRegistration.objects.filter(trial=OuterRef('pk'), student=student)
    trials = SportsTrial.objects.filter(signup_deadline__range=(today, soon.date())).annotate(
        already_joined=Exists(registrations), reserved=Count('registrations'),
    ).filter(already_joined=False, reserved__lt=F('capacity')).order_by('signup_deadline', 'date', 'starts_at')
    for trial in islice((trial for trial in trials if trial_start(trial) > now), 3):
        add('Trial sign-up closes soon', trial.sport, reverse('student_sports') + f'#trial-{trial.pk}',
            trial.signup_deadline.strftime('%d %b'))
    return tasks
