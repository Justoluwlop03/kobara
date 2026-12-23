"""Uploaded files, stored in the database (table stored_files).

Hosts like Render wipe the server's disk on every deploy, so nothing the app must keep lives on disk.
Files are small (PDFs up to MAX_DOCUMENT_MB, a logo up to 1 MB) and read rarely, so the database is fine.
"""

from sqlalchemy.orm import Session

from app.models import StoredFile


def put(db: Session, key: str, data: bytes, content_type: str) -> None:
    row = db.get(StoredFile, key)
    if row is None:
        db.add(StoredFile(key=key, data=data, size=len(data), content_type=content_type))
    else:
        row.data, row.size, row.content_type = data, len(data), content_type


def get(db: Session, key: str) -> StoredFile | None:
    return db.get(StoredFile, key)


def delete(db: Session, key: str) -> None:
    row = db.get(StoredFile, key)
    if row is not None:
        db.delete(row)
