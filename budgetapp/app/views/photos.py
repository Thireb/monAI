"""Receipt photo upload, delete, and private image responses for the new UI."""

from __future__ import annotations

from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404
from django.views import View

from budgetapp.app.views.line import editable_line, render_line_sheet
from budgetapp.models import SubExpense
from budgetapp.services.receipts import (
    ReceiptError,
    add_line_photo,
    add_spend_photo,
    owned_photos,
)


def _photo_bytes(data: bytes | memoryview) -> bytes:
    """Return image bytes from the database value."""
    return bytes(data)


class LinePhotoCreateView(LoginRequiredMixin, View):
    """Add a receipt photo to a budget line."""

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Save the photo, or show why it was rejected, then render the line sheet."""
        line = editable_line(request, pk)
        try:
            add_line_photo(line, request.FILES.get("photo"))
        except ReceiptError as exc:
            return render_line_sheet(request, line, photo_error=str(exc))
        return render_line_sheet(request, line, message="Photo saved.")


class SpendPhotoCreateView(LoginRequiredMixin, View):
    """Add a receipt photo to a spend or return."""

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Save the photo, or show why it was rejected, then render the line sheet."""
        spend = get_object_or_404(
            SubExpense.objects.select_related("expense__budget"),
            pk=pk,
            expense__budget__user=request.user,
            expense__budget__is_archived=False,
        )
        line = spend.expense
        try:
            add_spend_photo(spend, request.FILES.get("photo"))
        except ReceiptError as exc:
            return render_line_sheet(request, line, photo_error=str(exc))
        return render_line_sheet(request, line, message="Photo saved.")


class PhotoDeleteView(LoginRequiredMixin, View):
    """Delete one receipt photo. The sheet asks for a second tap first."""

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Delete the photo and render its line sheet again."""
        photo = get_object_or_404(
            owned_photos(request.user).select_related(
                "expense__budget", "sub_expense__expense__budget"
            ),
            pk=pk,
        )
        line = photo.owner_line()
        if line.budget.is_archived:
            return HttpResponse(status=404)
        photo.delete()
        return render_line_sheet(request, line, message="Photo deleted.")


class PhotoView(LoginRequiredMixin, View):
    """Send the full receipt image to its owner."""

    thumbnail = False

    def get(self, request: HttpRequest, pk: int) -> HttpResponse:
        """Return the JPEG, or 404 when the photo is not this user's."""
        photo = get_object_or_404(owned_photos(request.user), pk=pk)
        # owned_photos defers the blobs; load the one this response needs.
        photo.refresh_from_db(fields=["image", "thumbnail", "content_type"])
        data = photo.thumbnail if self.thumbnail else photo.image
        response = HttpResponse(_photo_bytes(data), content_type=photo.content_type)
        response["Cache-Control"] = "private, no-store"
        return response


class PhotoThumbView(PhotoView):
    """Send the receipt thumbnail to its owner."""

    thumbnail = True
