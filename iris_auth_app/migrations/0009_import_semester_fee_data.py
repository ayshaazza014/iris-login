import json
import os
from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.db import migrations
from django.db.models import Sum
from django.utils import timezone


def _load_fee_config():
    candidates = [
        os.path.join(settings.BASE_DIR, 'data', 'payments.json'),
        os.path.join(settings.BASE_DIR, 'iris_auth_app', 'data', 'payments.json'),
    ]
    path = next((candidate for candidate in candidates if os.path.exists(candidate)), None)
    if not path:
        return None
    with open(path, 'r', encoding='utf-8-sig') as handle:
        return json.load(handle)


def import_fee_data(apps, schema_editor):
    config = _load_fee_config()
    if not config:
        return

    FeeRecord = apps.get_model('iris_auth_app', 'FeeRecord')
    PaymentRecord = apps.get_model('iris_auth_app', 'PaymentRecord')
    IrisUser = apps.get_model('iris_auth_app', 'IrisUser')

    per_semester = Decimal(str(config.get('feeStructure', {}).get('perSemester', 100000)))
    today = timezone.localdate()
    due_date = today + timedelta(days=30)
    imported_usernames = set()

    for entry in config.get('students', []):
        username = (entry.get('username') or '').strip()
        user = IrisUser.objects.filter(username=username).first()
        if not user:
            continue
        imported_usernames.add(username)

        try:
            current_semester = int(entry.get('current_semester', 1) or 1)
        except (TypeError, ValueError):
            current_semester = 1

        fee_records = {}
        for semester in range(1, max(current_semester, 1) + 1):
            fee_record, _ = FeeRecord.objects.update_or_create(
                student=user,
                semester=semester,
                fee_type='Semester Fee',
                defaults={
                    'amount_due': per_semester,
                    'due_date': due_date,
                    'status': 'Pending',
                },
            )
            fee_records[semester] = fee_record

        for index, payment in enumerate(entry.get('payments', []), start=1):
            try:
                semester = int(payment.get('semester'))
                amount = Decimal(str(payment.get('amount', 0) or 0))
                payment_date = date.fromisoformat(str(payment.get('date')))
            except (TypeError, ValueError):
                continue

            fee_record = fee_records.get(semester)
            if fee_record is None or amount <= 0:
                continue

            mode = payment.get('mode') or 'Cash'
            valid_modes = {
                choice[0]
                for choice in PaymentRecord._meta.get_field('mode').choices
            }
            if mode not in valid_modes:
                mode = 'Cash'

            PaymentRecord.objects.update_or_create(
                receipt_no=f'IMPORT-{username}-{semester}-{index:02d}',
                defaults={
                    'student': user,
                    'fee_record': fee_record,
                    'semester': semester,
                    'amount': amount,
                    'date': payment_date,
                    'mode': mode,
                    'remarks': 'Imported from payments.json',
                    'recorded_by': None,
                },
            )

        for fee_record in fee_records.values():
            paid = PaymentRecord.objects.filter(fee_record=fee_record).aggregate(
                total=Sum('amount')
            )['total'] or Decimal('0')
            remaining = max(per_semester - paid, Decimal('0'))
            if remaining <= 0:
                status = 'Paid'
            elif paid > 0:
                status = 'Partial'
            elif fee_record.due_date and fee_record.due_date < today:
                status = 'Overdue'
            else:
                status = 'Pending'
            FeeRecord.objects.filter(pk=fee_record.pk).update(amount_paid=paid, status=status)

    # Students without JSON history still need one semester fee record so their
    # row, status, and summary all come from the same database source.
    for user in IrisUser.objects.filter(is_staff=False, is_superuser=False):
        if user.username in imported_usernames:
            continue
        FeeRecord.objects.update_or_create(
            student=user,
            semester=1,
            fee_type='Semester Fee',
            defaults={
                'amount_due': per_semester,
                'due_date': due_date,
                'amount_paid': Decimal('0'),
                'status': 'Pending',
            },
        )

    # Keep legacy component fee rows sensible in admin without using them in the
    # staff fee overview.
    for fee_record in FeeRecord.objects.filter(semester__isnull=True):
        if fee_record.amount_paid >= fee_record.amount_due:
            status = 'Paid'
        elif fee_record.amount_paid > 0:
            status = 'Partial'
        else:
            status = 'Pending'
        FeeRecord.objects.filter(pk=fee_record.pk).update(status=status)


class Migration(migrations.Migration):

    dependencies = [
        ('iris_auth_app', '0008_add_student_payment_records'),
    ]

    operations = [
        migrations.RunPython(import_fee_data, migrations.RunPython.noop),
    ]
