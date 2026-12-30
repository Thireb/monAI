"""Receipt photos: check an upload, store a JPEG in the database, and total the storage."""

from __future__ import annotations

from io import BytesIO
from typing import Any

from django.db.models import Count, Q, Sum
from PIL import Image, ImageOps, UnidentifiedImageError

from budgetapp.models import Expense, ReceiptPhoto, SubExpense

MAX_PHOTOS = 5
MAX_UPLOAD_BYTES = 8 * 1024 * 1024
FULL_SIDE = 1600
THUMB_SIDE = 240
JPEG_QUALITY = 85


class ReceiptError(Exception):
    """The upload cannot be saved. The message is safe to show on the line sheet."""


def format_bytes(size: int) -> str:
    """Return ``size`` as bytes, KB or MB."""
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"


def prepare_photo(upload: Any) -> tuple[bytes, bytes]:
    """Return a full JPEG and a thumbnail JPEG for ``upload``."""
    if upload is None:
        raise ReceiptError("Choose an image.")
    if upload.size > MAX_UPLOAD_BYTES:
        raise ReceiptError("Choose an image of 8 MB or less.")
    try:
        image = Image.open(upload)
        image.load()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ReceiptError("Choose an image.") from exc
    image = ImageOps.exif_transpose(image) or image
    if image.mode != "RGB":
        image = image.convert("RGB")
    return _jpeg(image, FULL_SIDE), _jpeg(image, THUMB_SIDE)


def add_line_photo(line: Expense, upload: Any) -> ReceiptPhoto:
    """Store one photo on ``line``, or raise ``ReceiptError``."""
    if line.photos.count() >= MAX_PHOTOS:
        raise ReceiptError("This line already has 5 photos.")
    return _store(prepare_photo(upload), expense=line)


def add_spend_photo(spend: SubExpense, upload: Any) -> ReceiptPhoto:
    """Store one photo on ``spend``, or raise ``ReceiptError``."""
    if spend.photos.count() >= MAX_PHOTOS:
        raise ReceiptError("This spend already has 5 photos.")
    return _store(prepare_photo(upload), sub_expense=spend)


def storage_summary() -> dict[str, Any]:
    """Return photo counts and byte totals, without loading image bytes."""
    photos = ReceiptPhoto.objects.all()
    totals = photos.aggregate(total=Sum("byte_size"), count=Count("id"))
    line_totals = photos.filter(expense__isnull=False).aggregate(
        total=Sum("byte_size"), count=Count("id")
    )
    spend_totals = photos.filter(sub_expense__isnull=False).aggregate(
        total=Sum("byte_size"), count=Count("id")
    )
    people: dict[str, dict[str, Any]] = {}
    rows = photos.values_list(
        "byte_size",
        "expense__budget__user__email",
        "sub_expense__expense__budget__user__email",
    )
    for byte_size, line_email, spend_email in rows:
        email = line_email or spend_email or "Unknown"
        person = people.setdefault(email, {"email": email, "count": 0, "bytes": 0})
        person["count"] += 1
        person["bytes"] += byte_size or 0
    people_rows = []
    for person in sorted(people.values(), key=lambda item: item["email"]):
        person["label"] = format_bytes(person["bytes"])
        people_rows.append(person)
    total_bytes = totals["total"] or 0
    count = totals["count"] or 0
    return {
        "count": count,
        "count_label": "1 photo" if count == 1 else f"{count} photos",
        "total_bytes": total_bytes,
        "total_label": format_bytes(total_bytes),
        "line_count": line_totals["count"] or 0,
        "line_label": format_bytes(line_totals["total"] or 0),
        "spend_count": spend_totals["count"] or 0,
        "spend_label": format_bytes(spend_totals["total"] or 0),
        "people": people_rows,
    }


def photo_queryset() -> Any:
    """Photos without the image bytes, for lists and ownership checks."""
    return ReceiptPhoto.objects.defer("image", "thumbnail")


def owned_photos(user: Any) -> Any:
    """Photos that belong to ``user``."""
    return photo_queryset().filter(
        Q(expense__budget__user=user) | Q(sub_expense__expense__budget__user=user)
    )


def _jpeg(image: Image.Image, side: int) -> bytes:
    """Resize ``image`` so its long side is at most ``side`` and return JPEG bytes."""
    copy = image.copy()
    copy.thumbnail((side, side))
    buffer = BytesIO()
    copy.save(buffer, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    return buffer.getvalue()


def _store(
    prepared: tuple[bytes, bytes],
    expense: Expense | None = None,
    sub_expense: SubExpense | None = None,
) -> ReceiptPhoto:
    """Save one prepared photo."""
    full, thumb = prepared
    return ReceiptPhoto.objects.create(
        expense=expense,
        sub_expense=sub_expense,
        image=full,
        thumbnail=thumb,
        content_type="image/jpeg",
        byte_size=len(full) + len(thumb),
    )
