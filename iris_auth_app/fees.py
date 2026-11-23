import json
import os
from decimal import Decimal

from django.conf import settings


DEFAULT_PER_SEMESTER = 100000


def load_fee_config():
    candidates = [
        os.path.join(settings.BASE_DIR, 'data', 'payments.json'),
        os.path.join(settings.BASE_DIR, 'iris_auth_app', 'data', 'payments.json'),
    ]
    path = next((p for p in candidates if os.path.exists(p)), candidates[-1])
    with open(path, 'r', encoding='utf-8-sig') as f:
        data = json.load(f)
    fee_structure = data.get('feeStructure', {})
    per_semester = int(fee_structure.get('perSemester', DEFAULT_PER_SEMESTER))
    students = data.get('students', [])
    return {'perSemester': per_semester, 'students': students}


def format_inr(amount):
    """Format amount as Indian currency: ₹1,00,000."""
    try:
        value = int(round(float(amount)))
    except (TypeError, ValueError):
        value = 0
    sign = '-' if value < 0 else ''
    value = abs(value)
    s = str(value)
    if len(s) <= 3:
        grouped = s
    else:
        grouped = s[-3:]
        s = s[:-3]
        while len(s) > 2:
            grouped = s[-2:] + ',' + grouped
            s = s[:-2]
        if s:
            grouped = s + ',' + grouped
    return f'₹{sign}{grouped}'


def _find_student_entry(config, user):
    for entry in config.get('students', []):
        if entry.get('username') and entry.get('username') == user.username:
            return entry
        if entry.get('student_id') and getattr(user, 'student_id', None) and entry.get('student_id') == user.student_id:
            return entry
    return None


def build_semester_rows(user, config):
    per_semester = int(config.get('perSemester', DEFAULT_PER_SEMESTER))
    entry = _find_student_entry(config, user) or {}
    current_semester = int(entry.get('current_semester', 1) or 1)
    payments = entry.get('payments', [])

    paid_by_sem = {}
    for p in payments:
        try:
            sem = int(p.get('semester'))
            amt = float(p.get('amount', 0) or 0)
        except (TypeError, ValueError):
            continue
        paid_by_sem[sem] = paid_by_sem.get(sem, 0.0) + amt

    max_sem = max([current_semester] + list(paid_by_sem.keys()) + [1])
    # Show at least up to current semester; also include any future paid semesters
    display_up_to = max(current_semester, max_sem)

    rows = []
    total_outstanding = 0
    for sem in range(1, display_up_to + 1):
        paid = paid_by_sem.get(sem, 0.0)
        total_fee = per_semester
        raw_remaining = total_fee - paid
        remaining = max(raw_remaining, 0)
        credit = max(paid - total_fee, 0)
        if sem > current_semester:
            status = 'Upcoming'
            remaining_display = '-'
            paid_display = format_inr(paid) if paid else format_inr(0)
            status_key = 'upcoming'
        else:
            if paid <= 0:
                status = 'Pending'
                status_key = 'pending'
            elif paid < total_fee:
                status = 'Partially Paid'
                status_key = 'partial'
            else:
                status = 'Paid'
                status_key = 'paid'
            remaining_display = format_inr(0) if credit > 0 else format_inr(remaining)
            paid_display = format_inr(paid)
            total_outstanding += remaining

        rows.append({
            'semester': sem,
            'total_fee': total_fee,
            'total_fee_display': format_inr(total_fee),
            'paid': paid,
            'paid_display': paid_display,
            'remaining': remaining,
            'remaining_display': remaining_display,
            'credit': credit,
            'credit_display': format_inr(credit) if credit > 0 else '',
            'status': status,
            'status_key': status_key,
            'is_due': sem <= current_semester,
        })

    return {
        'current_semester': current_semester,
        'rows': rows,
        'total_outstanding': total_outstanding,
        'total_outstanding_display': format_inr(total_outstanding),
        'per_semester': per_semester,
        'per_semester_display': format_inr(per_semester),
    }
