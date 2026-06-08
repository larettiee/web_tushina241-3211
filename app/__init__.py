import os

from flask import Flask, request, url_for
from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy


db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Для выполнения данного действия необходимо пройти процедуру аутентификации"
login_manager.login_message_category = "warning"


def create_app() -> Flask:
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-secret-change-me")
    app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
        "DATABASE_URL", "sqlite:///library.sqlite3"
    )
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["UPLOAD_FOLDER"] = os.path.join(app.root_path, "static", "uploads", "covers")
    app.config["STUDENT_GROUP"] = os.getenv("STUDENT_GROUP", "241-3211")
    app.config["STUDENT_NAME"] = os.getenv("STUDENT_NAME", "Тушина Валерия Николаевна")

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)

    from app.auth import bp as auth_bp
    from app.books import bp as books_bp
    from app.models import User

    @login_manager.user_loader
    def load_user(user_id: str):
        return db.session.get(User, int(user_id))

    @app.context_processor
    def inject_student_info():
        def page_url(page: int):
            args = request.args.to_dict(flat=False)
            args["page"] = [page]
            return url_for(request.endpoint, **args)

        return {
            "student_group": app.config["STUDENT_GROUP"],
            "student_name": app.config["STUDENT_NAME"],
            "page_url": page_url,
        }

    app.register_blueprint(auth_bp)
    app.register_blueprint(books_bp)
    return app
