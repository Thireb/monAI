"""Receipt photos on budget lines and spends, stored in the database."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from PIL import Image

from budgetapp.models import Budget, Expense, ReceiptPhoto, SubExpense

User = get_user_model()
D = Decimal


def image_upload(name: str = "receipt.jpg", size: tuple[int, int] = (80, 40)) -> SimpleUploadedFile:
    """Return a small JPEG upload."""
    buffer = BytesIO()
    Image.new("RGB", size, "red").save(buffer, format="JPEG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/jpeg")


class ReceiptPhotoTests(TestCase):
    """Upload, limits, privacy, delete, archived months, and the admin storage page."""

    def setUp(self) -> None:
        self.user = User.objects.create_user(
            username="photos", email="photos@example.com", password="testpassword"
        )
        self.client = Client()
        self.client.force_login(self.user)
        self.budget = Budget.objects.create(
            user=self.user, month=date(2026, 12, 1), income=D("1000")
        )
        self.line = Expense.objects.create(budget=self.budget, name="Rent", amount=D("400"))
        self.spend = SubExpense.objects.create(expense=self.line, name="Paid", amount=D("400"))

    def add_line_photo(self, upload: SimpleUploadedFile | None = None) -> object:
        return self.client.post(
            reverse("app:line_photo_create", kwargs={"pk": self.line.pk}),
            {"photo": upload or image_upload()},
        )

    def test_line_photo_is_stored_and_shown_on_the_sheet(self) -> None:
        response = self.add_line_photo()
        self.assertEqual(response.status_code, 200)
        photo = ReceiptPhoto.objects.get()
        self.assertEqual(photo.expense, self.line)
        self.assertIsNone(photo.sub_expense)
        self.assertTrue(photo.image)
        self.assertTrue(photo.thumbnail)
        self.assertEqual(photo.content_type, "image/jpeg")
        self.assertEqual(photo.byte_size, len(photo.image) + len(photo.thumbnail))
        sheet = self.client.get(reverse("app:line_sheet", kwargs={"pk": self.line.pk}))
        self.assertContains(sheet, reverse("app:photo_thumb", kwargs={"pk": photo.pk}))

    def test_spend_photo_is_stored(self) -> None:
        response = self.client.post(
            reverse("app:spend_photo_create", kwargs={"pk": self.spend.pk}),
            {"photo": image_upload()},
        )
        self.assertEqual(response.status_code, 200)
        photo = ReceiptPhoto.objects.get()
        self.assertEqual(photo.sub_expense, self.spend)
        self.assertIsNone(photo.expense)

    def test_sixth_photo_is_rejected(self) -> None:
        for index in range(5):
            self.add_line_photo(image_upload(f"receipt-{index}.jpg"))
        response = self.add_line_photo(image_upload("receipt-6.jpg"))
        self.assertContains(response, "already has 5 photos")
        self.assertEqual(ReceiptPhoto.objects.count(), 5)

    def test_image_over_8_mb_is_rejected(self) -> None:
        upload = SimpleUploadedFile(
            "big.jpg", b"x" * (8 * 1024 * 1024 + 1), content_type="image/jpeg"
        )
        response = self.add_line_photo(upload)
        self.assertContains(response, "8 MB or less")
        self.assertFalse(ReceiptPhoto.objects.exists())

    def test_non_image_is_rejected(self) -> None:
        upload = SimpleUploadedFile("note.txt", b"not an image", content_type="text/plain")
        response = self.add_line_photo(upload)
        self.assertContains(response, "Choose an image")
        self.assertFalse(ReceiptPhoto.objects.exists())

    def test_owner_can_open_photo_and_thumbnail(self) -> None:
        self.add_line_photo()
        photo = ReceiptPhoto.objects.get()
        full = self.client.get(reverse("app:photo", kwargs={"pk": photo.pk}))
        thumb = self.client.get(reverse("app:photo_thumb", kwargs={"pk": photo.pk}))
        self.assertEqual(full.status_code, 200)
        self.assertEqual(full["Content-Type"], "image/jpeg")
        self.assertEqual(bytes(full.content), bytes(photo.image))
        self.assertEqual(thumb.status_code, 200)
        self.assertEqual(bytes(thumb.content), bytes(photo.thumbnail))

    def test_other_user_cannot_open_or_add_photo(self) -> None:
        self.add_line_photo()
        photo = ReceiptPhoto.objects.get()
        other = User.objects.create_user(
            username="other", email="other@example.com", password="testpassword"
        )
        client = Client()
        client.force_login(other)
        self.assertEqual(client.get(reverse("app:photo", kwargs={"pk": photo.pk})).status_code, 404)
        response = client.post(
            reverse("app:line_photo_create", kwargs={"pk": self.line.pk}),
            {"photo": image_upload()},
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(ReceiptPhoto.objects.count(), 1)

    def test_delete_removes_the_photo(self) -> None:
        self.add_line_photo()
        photo = ReceiptPhoto.objects.get()
        response = self.client.post(reverse("app:photo_delete", kwargs={"pk": photo.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(ReceiptPhoto.objects.exists())

    def test_deleting_the_line_deletes_its_photos(self) -> None:
        self.add_line_photo()
        self.client.post(
            reverse("app:spend_photo_create", kwargs={"pk": self.spend.pk}),
            {"photo": image_upload("spend.jpg")},
        )
        self.line.delete()
        self.assertFalse(ReceiptPhoto.objects.exists())

    def test_archived_month_can_show_photos_and_cannot_add_them(self) -> None:
        self.add_line_photo()
        photo = ReceiptPhoto.objects.get()
        Budget.objects.filter(pk=self.budget.pk).update(is_archived=True)
        sheet = self.client.get(reverse("app:line_sheet", kwargs={"pk": self.line.pk}))
        self.assertEqual(sheet.status_code, 200)
        self.assertContains(sheet, reverse("app:photo_thumb", kwargs={"pk": photo.pk}))
        self.assertNotContains(sheet, "data-photo-gallery")
        self.assertNotContains(sheet, "Gallery")
        added = self.add_line_photo()
        self.assertEqual(added.status_code, 404)
        deleted = self.client.post(reverse("app:photo_delete", kwargs={"pk": photo.pk}))
        self.assertEqual(deleted.status_code, 404)
        self.assertEqual(ReceiptPhoto.objects.count(), 1)
        opened = self.client.get(reverse("app:photo", kwargs={"pk": photo.pk}))
        self.assertEqual(opened.status_code, 200)

    def test_admin_storage_page_shows_the_total(self) -> None:
        self.add_line_photo()
        photo = ReceiptPhoto.objects.get()
        staff = User.objects.create_user(
            username="staff",
            email="staff@example.com",
            password="testpassword",
            is_staff=True,
            is_superuser=True,
        )
        client = Client()
        client.force_login(staff)
        response = client.get(reverse("admin:budgetapp_receiptphoto_changelist"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Total storage")
        self.assertContains(response, "1 photo")
        self.assertGreater(photo.byte_size, 0)
        denied = self.client.get(reverse("admin:budgetapp_receiptphoto_changelist"))
        self.assertEqual(denied.status_code, 302)
