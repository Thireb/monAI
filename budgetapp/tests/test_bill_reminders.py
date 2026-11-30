"""Tests for bill reminders: the start of the alert window and the lines added to a month."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from budgetapp.bill_reminder_utils import (
    apply_bill_reminders_to_budget,
    reminder_start_date,
    sync_expense_bill_reminder,
)
from budgetapp.models import BillReminder, Budget, Expense

User = get_user_model()


class BillReminderUtilsTests(TestCase):
    """Unit tests for bill reminder utility helpers."""

    def setUp(self) -> None:
        self.user = User.objects.create_user(
            username="bruser", email="br@example.com", password="pw-test-12"
        )

    def test_reminder_starts_days_before_the_due_date(self) -> None:
        br = BillReminder(
            user=self.user,
            name="Tax",
            amount=Decimal("500"),
            next_bill_date=date(2026, 3, 20),
            remind_days_before=30,
        )
        self.assertEqual(reminder_start_date(br), date(2026, 2, 18))

    def test_apply_bill_reminder_creates_expense_and_advances(self) -> None:
        br = BillReminder.objects.create(
            user=self.user,
            name="Annual fee",
            amount=Decimal("120.00"),
            next_bill_date=date(2027, 5, 10),
            remind_days_before=14,
            recurrence_months=12,
        )
        budget = Budget.objects.create(
            user=self.user,
            month=date(2027, 5, 1),
            income=Decimal("2000.00"),
        )
        n = apply_bill_reminders_to_budget(budget)
        self.assertEqual(n, 1)
        self.assertEqual(budget.expenses.count(), 1)
        exp = budget.expenses.first()
        self.assertEqual(exp.name, "Annual fee")
        self.assertEqual(exp.bill_reminder_id, br.id)
        br.refresh_from_db()
        self.assertEqual(br.next_bill_date, date(2028, 5, 10))

    def test_apply_skips_when_linked_expense_exists(self) -> None:
        br = BillReminder.objects.create(
            user=self.user,
            name="Fee",
            amount=Decimal("50.00"),
            next_bill_date=date(2028, 1, 15),
        )
        budget = Budget.objects.create(
            user=self.user, month=date(2028, 1, 1), income=Decimal("100")
        )
        Expense.objects.create(
            budget=budget,
            name="Fee",
            amount=Decimal("50"),
            bill_reminder=br,
        )
        old_due = br.next_bill_date
        n = apply_bill_reminders_to_budget(budget)
        self.assertEqual(n, 0)
        br.refresh_from_db()
        self.assertEqual(br.next_bill_date, old_due)


class BillReminderViewTests(TestCase):
    """Bill reminders in the new UI: the More page lists them, a new month gets their lines."""

    def setUp(self) -> None:
        self.client = Client()
        self.user = User.objects.create_user(
            username="vuser", email="v@example.com", password="pw-test-12"
        )
        self.client.login(email="v@example.com", password="pw-test-12")

    def test_more_page_lists_bill_reminders(self) -> None:
        BillReminder.objects.create(
            user=self.user,
            name="Car insurance",
            amount=Decimal("120.00"),
            next_bill_date=date(2030, 6, 1),
        )
        r = self.client.get(reverse("app:manage"))
        self.assertContains(r, "Bill reminders")
        self.assertContains(r, "Car insurance")

    def test_month_create_applies_reminder(self) -> None:
        BillReminder.objects.create(
            user=self.user,
            name="Property tax",
            amount=Decimal("800.00"),
            next_bill_date=date(2030, 4, 5),
            remind_days_before=7,
        )
        r = self.client.post(reverse("app:month_create", kwargs={"year": 2030, "month": 4}))
        self.assertEqual(r.status_code, 302)
        b = Budget.objects.get(user=self.user, month=date(2030, 4, 1))
        self.assertEqual(b.expenses.count(), 1)
        self.assertEqual(b.expenses.first().name, "Property tax")

    def test_bill_sheet_collapses_reminder_schedule(self) -> None:
        r = self.client.get(reverse("app:manage_new", kwargs={"kind": "bill"}))
        self.assertContains(r, "Reminder schedule (optional)")
        self.assertContains(r, 'class="line-sheet__edit line-reminder"')
        self.assertNotContains(r, 'class="line-sheet__edit line-reminder" open')


class ExpenseBillReminderSyncTests(TestCase):
    """Line forms can attach or clear a bill reminder."""

    def setUp(self) -> None:
        self.client = Client()
        self.user = User.objects.create_user(
            username="syncuser", email="sync@example.com", password="pw-test-12"
        )
        self.client.login(email="sync@example.com", password="pw-test-12")
        self.budget = Budget.objects.create(
            user=self.user, month=date(2031, 3, 1), income=Decimal("50000")
        )
        self.month_kwargs = {"year": 2031, "month": 3}

    def test_sync_helper_attaches_and_clears(self) -> None:
        line = Expense.objects.create(budget=self.budget, name="Insurance", amount=Decimal("900"))
        sync_expense_bill_reminder(
            user=self.user,
            expense=line,
            enabled=True,
            next_bill_date=date(2032, 1, 10),
            remind_days_before=45,
            severity=BillReminder.Severity.LOW,
            recurrence_months=12,
        )
        line.refresh_from_db()
        self.assertIsNotNone(line.bill_reminder_id)
        br = BillReminder.objects.get(pk=line.bill_reminder_id)
        self.assertEqual(br.remind_days_before, 45)
        self.assertEqual(br.next_bill_date, date(2032, 1, 10))
        sync_expense_bill_reminder(
            user=self.user,
            expense=line,
            enabled=False,
            next_bill_date=None,
            remind_days_before=30,
            severity=BillReminder.Severity.MEDIUM,
            recurrence_months=12,
        )
        line.refresh_from_db()
        self.assertIsNone(line.bill_reminder_id)

    def test_add_line_with_reminder(self) -> None:
        url = reverse("app:line_create", kwargs=self.month_kwargs)
        response = self.client.post(
            url,
            {
                "line-name": "Insurance",
                "line-amount": "900",
                "line-bill_reminder_enabled": "on",
                "line-bill_reminder_next_date": "2032-01-10",
                "line-bill_reminder_days_before": "45",
                "line-bill_reminder_severity": BillReminder.Severity.LOW,
                "line-bill_reminder_recurrence_months": "12",
            },
        )
        self.assertContains(response, 'Added the line "Insurance"')
        line = Expense.objects.get(name="Insurance")
        self.assertIsNotNone(line.bill_reminder_id)
        br = line.bill_reminder
        assert br is not None
        self.assertEqual(br.remind_days_before, 45)
        self.assertEqual(br.next_bill_date, date(2032, 1, 10))

    def test_line_sheet_reminder_section_closed_by_default(self) -> None:
        line = Expense.objects.create(budget=self.budget, name="Rent", amount=Decimal("20000"))
        response = self.client.get(reverse("app:line_sheet", kwargs={"pk": line.pk}))
        self.assertContains(response, "Bill reminder (optional)")
        self.assertContains(response, 'class="line-sheet__edit line-reminder"')
        self.assertNotContains(response, 'class="line-sheet__edit line-reminder" open')

    def test_edit_line_opens_reminder_when_linked(self) -> None:
        line = Expense.objects.create(budget=self.budget, name="Tax", amount=Decimal("500"))
        sync_expense_bill_reminder(
            user=self.user,
            expense=line,
            enabled=True,
            next_bill_date=date(2031, 8, 1),
            remind_days_before=14,
            severity=BillReminder.Severity.MEDIUM,
            recurrence_months=12,
        )
        response = self.client.get(reverse("app:line_sheet", kwargs={"pk": line.pk}))
        self.assertContains(response, 'class="line-sheet__edit line-reminder" open')
        self.assertContains(response, 'value="2031-08-01"')
