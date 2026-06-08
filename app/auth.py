from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_user, logout_user
from werkzeug.security import check_password_hash

from app.models import User


bp = Blueprint("auth", __name__)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("books.index"))
    if request.method == "POST":
        user = User.query.filter_by(login=request.form.get("login", "").strip()).first()
        if user and check_password_hash(user.password_hash, request.form.get("password", "")):
            login_user(user, remember=bool(request.form.get("remember")))
            return redirect(request.args.get("next") or url_for("books.index"))
        flash("Невозможно аутентифицироваться с указанными логином и паролем", "danger")
    return render_template("login.html")


@bp.post("/logout")
def logout():
    logout_user()
    return redirect(request.referrer or url_for("books.index"))

