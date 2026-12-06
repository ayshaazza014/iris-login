from datetime import datetime

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Exists, F, OuterRef, Prefetch, Q
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from .models import CampusResource, ResourceBooking, ResourceSlot
from .on_duty import lock_students
from .sports import CAMPUS_TIMEZONE, campus_now, timetable_conflicts


class ResourceForm(forms.ModelForm):
    class Meta:
        model = CampusResource
        fields = ('name', 'location', 'description')


class SlotForm(forms.ModelForm):
    class Meta:
        model = ResourceSlot
        fields = ('resource', 'date', 'starts_at', 'ends_at')
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
            'starts_at': forms.TimeInput(attrs={'type': 'time'}),
            'ends_at': forms.TimeInput(attrs={'type': 'time'}),
        }

    def clean(self):
        values = super().clean()
        day, start = values.get('date'), values.get('starts_at')
        if day and start and datetime.combine(day, start, CAMPUS_TIMEZONE) <= campus_now():
            self.add_error('date', 'Choose a start time in the future.')
        return values


def _future_slots(now):
    return ResourceSlot.objects.filter(Q(date__gt=now.date()) | Q(date=now.date(), starts_at__gt=now.time()))


def _start(slot):
    return datetime.combine(slot.date, slot.starts_at, CAMPUS_TIMEZONE)


def booking_overview(student, timetable):
    future = _future_slots(campus_now())
    booked = ResourceBooking.objects.filter(slot=OuterRef('pk'), cancelled_at__isnull=True)
    slots = future.filter(blocked=False).annotate(
        occupied=Exists(booked),
    ).select_related('resource')
    reservations = student.resource_bookings.filter(
        cancelled_at__isnull=True, slot__in=future,
    ).select_related('slot__resource').order_by('slot__date', 'slot__starts_at')
    return {
        'slots': [(slot, timetable_conflicts(slot, timetable) if not slot.occupied else []) for slot in slots],
        'reservations': reservations,
    }


@transaction.atomic
def _reserve(student, pk, action):
    # Serialize student reservations and lock the slot before reading its availability.
    lock_students([student.pk])
    slots = ResourceSlot.objects.filter(pk=pk)
    if not slots.update(blocked=F('blocked')):
        raise Http404
    slot = slots.get()
    now = campus_now()
    if _start(slot) <= now:
        return False, 'This slot has already started.'
    active = slot.bookings.filter(cancelled_at__isnull=True)
    if action == 'cancel':
        changed = active.filter(student=student).update(cancelled_at=now)
        return (True, 'Booking cancelled. The slot is available again.') if changed else (False, 'You have no booking for this slot.')
    if slot.blocked:
        return False, 'Staff have blocked this slot.'
    if active.exists():
        return False, 'This slot is already booked. Choose another time.'
    if student.resource_bookings.filter(
        cancelled_at__isnull=True, slot__date=slot.date, slot__starts_at__lt=slot.ends_at, slot__ends_at__gt=slot.starts_at,
    ).exists():
        return False, 'You already have a campus booking that overlaps this slot.'
    ResourceBooking.objects.create(slot=slot, student=student)
    return True, 'Booking confirmed. Find it under My bookings.'


@login_required(login_url='login')
@require_http_methods(['POST'])
def student_slot_action(request, pk):
    if request.user.is_staff or request.user.is_superuser:
        raise PermissionDenied
    action = request.POST.get('action')
    if action not in ('book', 'cancel'):
        return HttpResponseBadRequest('Choose book or cancel.')
    success, notice = _reserve(request.user, pk, action)
    messages.add_message(request, messages.SUCCESS if success else messages.ERROR, notice)
    return redirect('student_resource_booking')


@transaction.atomic
def _publish_slot(form):
    values = form.cleaned_data
    resource = values['resource']
    CampusResource.objects.filter(pk=resource.pk).update(name=F('name'))
    if resource.slots.filter(
        date=values['date'], starts_at__lt=values['ends_at'], ends_at__gt=values['starts_at'],
    ).exists():
        form.add_error('starts_at', 'This time overlaps an existing slot for the resource.')
        return False
    form.save()
    return True


@login_required(login_url='staff_login')
@require_http_methods(['GET', 'POST'])
def staff_resource_booking(request):
    if not request.user.is_staff:
        raise PermissionDenied
    action = request.POST.get('action') if request.method == 'POST' else ''
    if action not in ('', 'resource', 'slot'):
        return HttpResponseBadRequest('Choose a resource or slot.')
    resource_form = ResourceForm(request.POST if action == 'resource' else None)
    slot_form = SlotForm(request.POST if action == 'slot' else None)
    if resource_form.is_valid():
        try:
            with transaction.atomic():
                resource_form.save()
        except IntegrityError:
            resource_form.add_error('name', 'A resource with this name already exists.')
        else:
            messages.success(request, 'Campus resource added.')
            return redirect('staff_resource_booking')
    if slot_form.is_valid() and _publish_slot(slot_form):
        messages.success(request, 'Booking slot published.')
        return redirect('staff_resource_booking')
    active = ResourceBooking.objects.filter(cancelled_at__isnull=True).select_related('student')
    return render(request, 'iris_auth_app/resources/staff.html', {
        'resource_form': resource_form, 'slot_form': slot_form,
        'slots': _future_slots(campus_now()).select_related('resource').prefetch_related(
            Prefetch('bookings', queryset=active, to_attr='active_bookings'),
        ),
    })


@login_required(login_url='staff_login')
@require_http_methods(['POST'])
def staff_slot_availability(request, pk):
    if not request.user.is_staff:
        raise PermissionDenied
    action = request.POST.get('action')
    if action not in ('block', 'reopen'):
        return HttpResponseBadRequest('Choose block or reopen.')
    with transaction.atomic():
        slots = ResourceSlot.objects.filter(pk=pk)
        if not slots.update(blocked=F('blocked')):
            raise Http404
        slot = slots.get()
        if _start(slot) <= campus_now():
            messages.error(request, 'This slot has already started.')
        elif action == 'block' and slot.bookings.filter(cancelled_at__isnull=True).exists():
            messages.error(request, 'An active booking already exists for this slot.')
        else:
            slot.blocked = action == 'block'
            slot.save(update_fields=['blocked'])
            messages.success(request, 'Slot blocked.' if slot.blocked else 'Slot reopened.')
    return redirect('staff_resource_booking')
