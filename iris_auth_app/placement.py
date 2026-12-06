from collections import Counter
from datetime import timedelta

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.forms import inlineformset_factory
from django.http import Http404, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .jooble import internship_feed
from .models import AptitudeAttempt, AptitudeQuestion, AptitudeQuiz, InternshipBookmark, InternshipPost
from .sports import CAMPUS_TIMEZONE, campus_now


class QuizForm(forms.ModelForm):
    class Meta:
        model = AptitudeQuiz
        fields = ('title', 'opens_at', 'closes_at', 'duration_minutes')
        labels = {'opens_at': 'Opens (IST)', 'closes_at': 'Deadline (IST)'}
        widgets = {
            name: forms.DateTimeInput(format='%Y-%m-%dT%H:%M', attrs={'type': 'datetime-local'})
            for name in ('opens_at', 'closes_at')
        }


QuestionsFormSet = inlineformset_factory(
    AptitudeQuiz, AptitudeQuestion, extra=1, max_num=30, validate_max=True,
    fields=('topic', 'prompt', 'option_1', 'option_2', 'option_3', 'option_4', 'correct_option', 'explanation'),
    widgets={name: forms.Textarea(attrs={'rows': 2}) for name in ('prompt', 'explanation')},
)


class InternshipForm(forms.ModelForm):
    class Meta:
        model = InternshipPost
        fields = ('title', 'company', 'location', 'mode', 'eligibility', 'deadline', 'apply_url', 'is_open')
        widgets = {'deadline': forms.DateInput(attrs={'type': 'date'})}


def _staff(user):
    if not user.is_staff:
        raise PermissionDenied


def _student(user):
    if user.is_staff or user.is_superuser:
        raise PermissionDenied


def _quiz_row(quiz, now, attempt=None):
    return {
        'quiz': quiz, 'upcoming': now < quiz.opens_at, 'closed': now >= quiz.closes_at,
        'attempt': attempt,
        'finished': attempt and (attempt.submitted_at or now >= _deadline(attempt, quiz)),
    }


def _deadline(attempt, quiz):
    return min(quiz.closes_at, attempt.started_at + timedelta(minutes=quiz.duration_minutes))


@login_required(login_url='login')
def student_training(request):
    _student(request.user)
    now = timezone.now()
    quizzes = AptitudeQuiz.objects.filter(published_week__isnull=False)
    attempts = {attempt.quiz_id: attempt for attempt in AptitudeAttempt.objects.filter(student=request.user)}
    return render(request, 'iris_auth_app/placement/home.html', {
        'rows': [_quiz_row(quiz, now, attempts.get(quiz.pk)) for quiz in quizzes],
    })


@login_required(login_url='staff_login')
def staff_training(request):
    _staff(request.user)
    return render(request, 'iris_auth_app/placement/staff.html', {
        'quizzes': AptitudeQuiz.objects.all(), 'internships': InternshipPost.objects.all(),
    })


@login_required(login_url='staff_login')
@require_http_methods(['GET', 'POST'])
def edit_quiz(request, pk=None):
    _staff(request.user)
    with timezone.override(CAMPUS_TIMEZONE), transaction.atomic():
        if pk and request.method == 'POST':
            AptitudeQuiz.objects.filter(pk=pk).update(duration_minutes=F('duration_minutes'))
        quiz = get_object_or_404(AptitudeQuiz, pk=pk) if pk else AptitudeQuiz()
        if quiz.published_week:
            return redirect('placement_quiz_summary', pk=quiz.pk)
        data = request.POST if request.method == 'POST' else None
        form = QuizForm(data, instance=quiz)
        questions = QuestionsFormSet(data, instance=quiz)
        if request.method == 'POST' and form.is_valid() and questions.is_valid():
            quiz = form.save(commit=False)
            publish = request.POST.get('action') == 'publish'
            preview = request.POST.get('action') == 'preview'
            if preview:
                preview_questions = [question_form.instance for question_form in questions
                                     if question_form.cleaned_data and not question_form.cleaned_data.get('DELETE')]
                return render(request, 'iris_auth_app/placement/editor.html', {
                    'form': form, 'questions': questions, 'heading': 'Weekly aptitude quiz',
                    'preview': preview_questions,
                })
            if publish:
                active = any(question_form.cleaned_data and not question_form.cleaned_data.get('DELETE')
                             for question_form in questions)
                if not active or quiz.closes_at <= timezone.now():
                    form.add_error(None, 'A published quiz needs at least one question and a future deadline.')
                else:
                    day = timezone.localtime(quiz.opens_at).date()
                    quiz.published_week = day - timedelta(days=day.weekday())
            if not form.errors:
                try:
                    with transaction.atomic():
                        quiz.save()
                        questions.instance = quiz
                        questions.save()
                except IntegrityError:
                    form.add_error(None, 'A quiz is already published for that week.')
                else:
                    messages.success(request, 'Quiz published.' if publish else 'Draft saved.')
                    return redirect('placement_staff' if publish else 'placement_edit_quiz', **(
                        {} if publish else {'pk': quiz.pk}
                    ))
        return render(request, 'iris_auth_app/placement/editor.html', {
            'form': form, 'questions': questions, 'heading': 'Weekly aptitude quiz',
        })


@login_required(login_url='login')
@require_http_methods(['GET', 'POST'])
@never_cache
def take_quiz(request, pk):
    _student(request.user)
    quizzes = AptitudeQuiz.objects.filter(published_week__isnull=False)
    if request.method == 'POST':
        with transaction.atomic():
            # Serialize starts, autosaves and final submission, including on SQLite.
            if not quizzes.filter(pk=pk).update(duration_minutes=F('duration_minutes')):
                raise Http404
            quiz = quizzes.get(pk=pk)
            now = timezone.now()
            action = request.POST.get('action')
            if action == 'start':
                if quiz.opens_at <= now < quiz.closes_at:
                    AptitudeAttempt.objects.get_or_create(quiz=quiz, student=request.user, defaults={'started_at': now})
                return redirect('placement_take_quiz', pk=pk)
            if action not in ('save', 'submit'):
                return HttpResponseBadRequest('Choose start, save, or submit.')
            attempt = get_object_or_404(AptitudeAttempt, quiz=quiz, student=request.user)
            if attempt.submitted_at or now >= _deadline(attempt, quiz):
                if action == 'save':
                    return JsonResponse({'error': 'This attempt has ended.'}, status=409)
            else:
                ids = {str(question_id) for question_id in quiz.questions.values_list('pk', flat=True)}
                if action == 'save':
                    question_id, choice = request.POST.get('question'), request.POST.get('choice')
                    if question_id not in ids or choice not in ('1', '2', '3', '4'):
                        return JsonResponse({'error': 'Invalid answer.'}, status=400)
                    attempt.answers[question_id] = int(choice)
                    attempt.save(update_fields=['answers'])
                    return JsonResponse({'saved': True})
                attempt.answers = {
                    key: int(request.POST[key]) for key in ids if request.POST.get(key) in ('1', '2', '3', '4')
                }
                attempt.submitted_at = now
                attempt.save(update_fields=['answers', 'submitted_at'])
            return redirect('placement_take_quiz', pk=pk)

    quiz = get_object_or_404(quizzes, pk=pk)
    now = timezone.now()
    attempt = AptitudeAttempt.objects.filter(quiz=quiz, student=request.user).first()
    row = _quiz_row(quiz, now, attempt)
    context = {'row': row}
    if attempt and not row['finished']:
        context['remaining'] = max(0, int((_deadline(attempt, quiz) - now).total_seconds() * 1000))
        context['items'] = [(question, attempt.answers.get(str(question.pk))) for question in quiz.questions.all()]
    elif attempt and row['closed']:
        results, topics = _quiz_results(list(quiz.questions.all()), attempt.answers)
        context.update(results=results, topics=topics, score=sum(result['correct'] for result in results))
    return render(request, 'iris_auth_app/placement/quiz.html', context)


def _quiz_results(questions, answers):
    total, correct = Counter(), Counter()
    results = []
    for question in questions:
        selected = answers.get(str(question.pk))
        right = selected == question.correct_option
        options = dict(question.options)
        results.append({
            'question': question, 'correct': right, 'selected': options.get(selected, 'Unanswered'),
            'answer': options[question.correct_option],
        })
        total[question.topic] += 1
        correct[question.topic] += right
    topics = sorted(
        [(topic, correct[topic], count) for topic, count in total.items()],
        key=lambda row: (row[1] / row[2], row[0]),
    )
    return results, topics


@login_required(login_url='staff_login')
def quiz_summary(request, pk):
    _staff(request.user)
    quiz = get_object_or_404(AptitudeQuiz, pk=pk, published_week__isnull=False)
    now = timezone.now()
    questions = list(quiz.questions.all())
    attempts = list(quiz.attempts.all())
    finished = [attempt for attempt in attempts if attempt.submitted_at or now >= _deadline(attempt, quiz)]
    missed = Counter()
    for attempt in finished:
        missed.update(question.pk for question in questions
                      if attempt.answers.get(str(question.pk)) != question.correct_option)
    average = None
    if finished and questions:
        average = 100 * (1 - sum(missed.values()) / (len(finished) * len(questions)))
    return render(request, 'iris_auth_app/placement/summary.html', {
        'quiz': quiz, 'started': len(attempts), 'finished': len(finished), 'average': average,
        'missed_questions': sorted(
            [(question, missed[question.pk]) for question in questions if missed[question.pk]],
            key=lambda item: -item[1],
        ),
    })


@login_required(login_url='staff_login')
@require_http_methods(['GET', 'POST'])
def edit_internship(request, pk=None):
    _staff(request.user)
    internship = get_object_or_404(InternshipPost, pk=pk) if pk else None
    form = InternshipForm(request.POST if request.method == 'POST' else None, instance=internship)
    if form.is_valid():
        form.save()
        messages.success(request, 'Internship post saved.')
        return redirect('placement_staff')
    return render(request, 'iris_auth_app/placement/editor.html', {
        'form': form, 'heading': 'Internship post',
    })


@login_required(login_url='login')
@require_http_methods(['GET', 'POST'])
def internships(request):
    _student(request.user)
    today = campus_now().date()
    open_posts = InternshipPost.objects.filter(is_open=True, deadline__gte=today)
    bookmarks = InternshipBookmark.objects.filter(student=request.user)
    if request.method == 'POST':
        post_id = request.POST.get('internship', '')
        if not post_id.isascii() or not post_id.isdecimal() or len(post_id) > 18:
            return HttpResponseBadRequest('Choose an internship.')
        post = get_object_or_404(InternshipPost, pk=int(post_id))
        action = request.POST.get('action')
        if action == 'remove':
            bookmarks.filter(internship=post).delete()
        elif action in InternshipBookmark.Status.values:
            if action == InternshipBookmark.Status.APPLIED:
                bookmarks.filter(internship=post).update(status=action)
            elif post.is_open and post.deadline >= today:
                bookmarks.get_or_create(student=request.user, internship=post, defaults={'status': action})
        else:
            return HttpResponseBadRequest('Choose save, applied, or remove.')
        return redirect('placement_internships')

    query = request.GET.get('q', '').strip()[:140]
    mode = request.GET.get('mode', '')
    if query:
        open_posts = open_posts.filter(Q(title__icontains=query) | Q(company__icontains=query) | Q(location__icontains=query))
    if mode in InternshipPost.Mode.values:
        open_posts = open_posts.filter(mode=mode)
    saved = list(bookmarks.select_related('internship'))
    saved_ids = {bookmark.internship_id for bookmark in saved}
    live_posts, live_status = internship_feed()
    if query:
        live_posts = [
            post for post in live_posts
            if query.casefold() in ' '.join(post[field] for field in ('title', 'company', 'location')).casefold()
        ]
    return render(request, 'iris_auth_app/placement/internships.html', {
        'posts': open_posts.exclude(pk__in=saved_ids), 'saved': saved, 'today': today,
        'query': query, 'mode': mode, 'modes': InternshipPost.Mode.choices,
        'live_posts': live_posts, 'live_status': live_status,
        'indeed_partner': getattr(settings, 'PLACEMENT_INDEED_PARTNER_ID', '') if request.is_secure() else '',
        'indeed_placement': getattr(settings, 'PLACEMENT_INDEED_PLACEMENT_ID', ''),
    })
