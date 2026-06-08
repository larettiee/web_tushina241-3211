import hashlib
import os
import uuid
from datetime import date, datetime, time
from functools import wraps
from typing import Optional

import bleach
import markdown
from flask import current_app, flash, redirect, request, session, url_for
from flask_login import current_user
from werkzeug.utils import secure_filename

from app import db
from app.models import BookView, Cover


ALLOWED_HTML_TAGS = [
    "a",
    "abbr",
    "b",
    "blockquote",
    "br",
    "code",
    "em",
    "h1",
    "h2",
    "h3",
    "i",
    "li",
    "ol",
    "p",
    "pre",
    "strong",
    "ul",
]
ALLOWED_HTML_ATTRIBUTES = {"a": ["href", "title", "rel"]}


def clean_markdown_source(value: str) -> str:
    return bleach.clean(value or "", tags=[], strip=True)


def markdown_to_html(value: str) -> str:
    raw_html = markdown.markdown(value or "", extensions=["extra", "sane_lists"])
    return bleach.clean(raw_html, tags=ALLOWED_HTML_TAGS, attributes=ALLOWED_HTML_ATTRIBUTES, strip=True)


def role_required(*roles: str):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                flash("Для выполнения данного действия необходимо пройти процедуру аутентификации", "warning")
                return redirect(url_for("auth.login", next=request.full_path))
            if not current_user.has_role(*roles):
                flash("У вас недостаточно прав для выполнения данного действия", "danger")
                return redirect(url_for("books.index"))
            return view(*args, **kwargs)

        return wrapped

    return decorator


def viewer_session_id() -> str:
    if "viewer_session_id" not in session:
        session["viewer_session_id"] = uuid.uuid4().hex
    return session["viewer_session_id"]


def record_book_view(book_id: int) -> None:
    sid = viewer_session_id()
    today_start = datetime.combine(date.today(), time.min)
    today_end = datetime.combine(date.today(), time.max)
    query = BookView.query.filter(
        BookView.book_id == book_id,
        BookView.viewed_at.between(today_start, today_end),
    )
    if current_user.is_authenticated:
        query = query.filter(BookView.user_id == current_user.id)
    else:
        query = query.filter(BookView.user_id.is_(None), BookView.session_id == sid)
    if query.count() >= 10:
        return
    db.session.add(
        BookView(
            book_id=book_id,
            user_id=current_user.id if current_user.is_authenticated else None,
            session_id=sid,
        )
    )
    db.session.commit()


def parse_int(value, default=None):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def date_bounds(start_value: Optional[str], end_value: Optional[str]):
    try:
        start = datetime.combine(date.fromisoformat(start_value), time.min) if start_value else None
        end = datetime.combine(date.fromisoformat(end_value), time.max) if end_value else None
    except ValueError:
        return None, None
    return start, end


def create_cover_from_upload(book, uploaded_file):
    data = uploaded_file.read()
    uploaded_file.seek(0)
    md5_hash = hashlib.md5(data).hexdigest()
    existing = Cover.query.filter_by(md5_hash=md5_hash).first()
    original_name = secure_filename(uploaded_file.filename or "cover")
    _, ext = os.path.splitext(original_name)

    cover = Cover(
        filename=existing.filename if existing else original_name,
        mime_type=uploaded_file.mimetype or "application/octet-stream",
        md5_hash=md5_hash,
        book=book,
    )
    db.session.add(cover)
    db.session.flush()

    if existing:
        return cover, None

    cover.filename = f"{cover.id}{ext.lower() or '.bin'}"
    destination = os.path.join(current_app.config["UPLOAD_FOLDER"], cover.filename)
    return cover, (destination, data)


def delete_cover_file_if_unused(filename: str) -> None:
    if not filename or Cover.query.filter_by(filename=filename).count() > 0:
        return
    path = os.path.join(current_app.config["UPLOAD_FOLDER"], filename)
    if os.path.exists(path):
        os.remove(path)
