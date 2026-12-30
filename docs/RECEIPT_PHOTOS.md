# Receipt photos

A budget line and each spend or return on that line can hold receipt photos.
The image bytes are stored in the database.

## Objects

- A bill is a budget line (`Expense`).
- A sub bill is a spend or return (`SubExpense`).
- A bill reminder is a schedule. Photos attach to the line or the spend, not to the reminder.

Each line can have 5 photos. Each spend or return can have 5 photos.

## Storage

`ReceiptPhoto` belongs to either a line or a spend, never both.

Each row stores:

- the full JPEG
- a smaller JPEG thumbnail
- the content type
- the byte size of both images
- the time it was added

MariaDB keeps the bytes in `LONGBLOB` columns. Pages load the thumbnail and the photo id.
The full image is read only when someone opens it.

Deleting a line or a spend deletes its photo rows.

The MariaDB service sets `max_allowed_packet` to 32M so one processed photo fits in a packet.
Django accepts an upload of up to 8 MB. The existing database dump includes the photos.

## Upload

The uploaded file must be a real image and at most 8 MB.
The server turns it upright from its camera orientation, resizes the long side to 1600 px,
saves a JPEG, and drops location data. The thumbnail long side is 240 px.

A 6th photo, a file that is not an image, or a file over 8 MB is rejected.
The line sheet shows the error and keeps the existing photos.

## Privacy

A signed-in owner can open the full photo and the thumbnail.
Anyone else, including a signed-in user who does not own the line, gets 404.
The service worker does not cache photo responses.

## Line sheet

The line sheet shows the line's photos and a thumbnail on each spend that has photos.

- A phone or tablet shows **Camera** and **Gallery**.
- A computer shows **Gallery** only.
- Delete asks for a second tap.
- Quick add stays amount and line. A photo is added from the line sheet after the spend is saved.

An archived month can open the line sheet to view photos and spends.
It cannot add or delete photos, and it cannot change the line.

## Admin

Staff can open the receipt photo list in Django admin.
That page shows the total storage used by all receipt photos, the photo count,
the split between line photos and spend photos, and a total for each person.

The total is the sum of the stored byte sizes. The page does not load the image bytes.
A user who is not staff cannot open admin.

## Out of scope

Offline quick add, the PDF report, and the JSON export stay without photos.
