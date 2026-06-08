import csv
from datetime import datetime, timedelta
from io import StringIO

from flask import Blueprint, Response, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import desc, func

from app import db
from app.models import Book, BookView, Genre, Review
from app.utils import (
    clean_markdown_source,
    create_cover_from_upload,
    date_bounds,
    delete_cover_file_if_unused,
    markdown_to_html,
    parse_int,
    record_book_view,
    role_required,
    viewer_session_id,
)


bp = Blueprint("books", __name__)
PER_PAGE = 10
RATING_LABELS = {
    5: "отлично",
    4: "хорошо",
    3: "удовлетворительно",
    2: "неудовлетворительно",
    1: "плохо",
    0: "ужасно",
}


@bp.app_template_filter("md")
def markdown_filter(value):
    return markdown_to_html(value)


@bp.app_template_filter("rating_label")
def rating_label(value):
    return RATING_LABELS.get(value, value)


def current_view_filter(query):
    sid = viewer_session_id()
    if current_user.is_authenticated:
        return query.filter(BookView.user_id == current_user.id)
    return query.filter(BookView.user_id.is_(None), BookView.session_id == sid)


@bp.route("/")
def index():
    page = request.args.get("page", 1, type=int)
    books = Book.query.order_by(desc(Book.year), Book.title).paginate(
        page=page, per_page=PER_PAGE, error_out=False
    )
    three_months_ago = datetime.utcnow() - timedelta(days=90)
    popular_books = (
        db.session.query(Book, func.count(BookView.id).label("views_count"))
        .join(BookView)
        .filter(BookView.viewed_at >= three_months_ago)
        .group_by(Book.id)
        .order_by(desc("views_count"), Book.title)
        .limit(5)
        .all()
    )
    recent_rows = (
        current_view_filter(BookView.query)
        .order_by(BookView.viewed_at.desc())
        .limit(30)
        .all()
    )
    recent_books = []
    seen = set()
    for view in recent_rows:
        if view.book_id not in seen:
            seen.add(view.book_id)
            recent_books.append(view.book)
        if len(recent_books) == 5:
            break
    return render_template(
        "index.html",
        books=books,
        popular_books=popular_books,
        recent_books=recent_books,
    )


@bp.route("/books/add", methods=["GET", "POST"])
@role_required("admin")
def add_book():
    genres = Genre.query.order_by(Genre.name).all()
    if request.method == "POST":
        return save_book(None, genres)
    return render_template("book_form.html", book=None, genres=genres, selected_genres=[])


@bp.route("/books/<int:book_id>/edit", methods=["GET", "POST"])
@role_required("admin", "moderator")
def edit_book(book_id):
    book = db.get_or_404(Book, book_id)
    genres = Genre.query.order_by(Genre.name).all()
    if request.method == "POST":
        return save_book(book, genres)
    return render_template(
        "book_form.html",
        book=book,
        genres=genres,
        selected_genres=[genre.id for genre in book.genres],
    )


def save_book(book, genres):
    is_new = book is None
    selected_ids = [parse_int(value) for value in request.form.getlist("genres") if parse_int(value)]
    uploaded_file = request.files.get("cover")
    pending_file = None
    try:
        if is_new:
            if not uploaded_file or not uploaded_file.filename:
                raise ValueError("cover is required")
            book = Book()
            db.session.add(book)

        book.title = request.form.get("title", "").strip()
        book.short_description = clean_markdown_source(request.form.get("short_description", ""))
        book.year = parse_int(request.form.get("year"))
        book.publisher = request.form.get("publisher", "").strip()
        book.author = request.form.get("author", "").strip()
        book.pages = parse_int(request.form.get("pages"))
        book.genres = Genre.query.filter(Genre.id.in_(selected_ids)).all()

        if not all([book.title, book.short_description, book.year, book.publisher, book.author, book.pages]) or not book.genres:
            raise ValueError("invalid form")
        if is_new:
            db.session.flush()
            _, pending_file = create_cover_from_upload(book, uploaded_file)
        db.session.commit()
        if pending_file:
            destination, data = pending_file
            with open(destination, "wb") as file:
                file.write(data)
        flash("Данные книги успешно сохранены", "success")
        return redirect(url_for("books.view_book", book_id=book.id))
    except Exception:
        db.session.rollback()
        flash("При сохранении данных возникла ошибка. Проверьте корректность введённых данных.", "danger")
        return render_template(
            "book_form.html",
            book=book if not is_new else None,
            genres=genres,
            selected_genres=selected_ids,
        )


@bp.post("/books/<int:book_id>/delete")
@role_required("admin")
def delete_book(book_id):
    book = db.get_or_404(Book, book_id)
    title = book.title
    filename = book.cover.filename if book.cover else None
    db.session.delete(book)
    db.session.commit()
    delete_cover_file_if_unused(filename)
    flash(f"Книга «{title}» успешно удалена", "success")
    return redirect(url_for("books.index"))


@bp.route("/books/<int:book_id>")
def view_book(book_id):
    book = db.get_or_404(Book, book_id)
    record_book_view(book.id)
    reviews = (
        Review.query.filter_by(book_id=book.id)
        .order_by(Review.created_at.desc())
        .all()
    )
    user_review = None
    if current_user.is_authenticated:
        user_review = Review.query.filter_by(book_id=book.id, user_id=current_user.id).first()
        if user_review:
            reviews = [review for review in reviews if review.id != user_review.id]
    return render_template(
        "book_view.html",
        book=book,
        reviews=reviews,
        user_review=user_review,
    )


@bp.route("/books/<int:book_id>/reviews/new", methods=["GET", "POST"])
@role_required("admin", "moderator", "user")
def add_review(book_id):
    book = db.get_or_404(Book, book_id)
    existing = Review.query.filter_by(book_id=book.id, user_id=current_user.id).first()
    if existing:
        flash("Вы уже оставляли рецензию на эту книгу", "info")
        return redirect(url_for("books.view_book", book_id=book.id))
    if request.method == "POST":
        try:
            rating = parse_int(request.form.get("rating"))
            text = clean_markdown_source(request.form.get("text", ""))
            if rating not in RATING_LABELS or not text:
                raise ValueError("invalid review")
            db.session.add(Review(book=book, user=current_user, rating=rating, text=text))
            db.session.commit()
            flash("Рецензия успешно сохранена", "success")
            return redirect(url_for("books.view_book", book_id=book.id))
        except Exception:
            db.session.rollback()
            flash("При сохранении рецензии возникла ошибка", "danger")
    selected_rating = request.form.get("rating", 5, type=int)
    return render_template(
        "review_form.html",
        book=book,
        rating_labels=RATING_LABELS,
        selected_rating=selected_rating,
    )


@bp.route("/stats")
@role_required("admin")
def stats():
    tab = request.args.get("tab", "log")
    page = request.args.get("page", 1, type=int)
    start, end = date_bounds(request.args.get("date_from"), request.args.get("date_to"))
    log_rows = None
    view_rows = None
    if tab == "views":
        query = book_view_stats_query(start, end)
        view_rows = query.paginate(page=page, per_page=PER_PAGE, error_out=False)
    else:
        tab = "log"
        log_rows = BookView.query.order_by(BookView.viewed_at.desc()).paginate(
            page=page, per_page=PER_PAGE, error_out=False
        )
    return render_template("stats.html", tab=tab, log_rows=log_rows, view_rows=view_rows)


def book_view_stats_query(start=None, end=None):
    query = (
        db.session.query(Book.title, func.count(BookView.id).label("views_count"))
        .join(BookView, Book.id == BookView.book_id)
        .filter(BookView.user_id.is_not(None))
    )
    if start:
        query = query.filter(BookView.viewed_at >= start)
    if end:
        query = query.filter(BookView.viewed_at <= end)
    return query.group_by(Book.id).order_by(desc("views_count"), Book.title)


@bp.route("/stats/log.csv")
@role_required("admin")
def export_log_csv():
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["№", "ФИО пользователя", "Название книги", "Дата и время просмотра"])
    rows = BookView.query.order_by(BookView.viewed_at.desc()).all()
    for index, view in enumerate(rows, start=1):
        writer.writerow(
            [
                index,
                view.user.full_name if view.user else "Неаутентифицированный пользователь",
                view.book.title,
                view.viewed_at.strftime("%d.%m.%Y %H:%M:%S"),
            ]
        )
    return csv_response(output.getvalue(), f"user_actions_{datetime.now():%Y-%m-%d}.csv")


@bp.route("/stats/views.csv")
@role_required("admin")
def export_views_csv():
    start, end = date_bounds(request.args.get("date_from"), request.args.get("date_to"))
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["№", "Название книги", "Количество просмотров"])
    for index, row in enumerate(book_view_stats_query(start, end).all(), start=1):
        writer.writerow([index, row.title, row.views_count])
    return csv_response(output.getvalue(), f"book_views_{datetime.now():%Y-%m-%d}.csv")


def csv_response(content: str, filename: str):
    return Response(
        "\ufeff" + content,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
