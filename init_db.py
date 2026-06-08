from werkzeug.security import generate_password_hash

from app import create_app, db
from app.models import Genre, Role, User


def seed_reference_data() -> None:
    roles = {
        "admin": "Суперпользователь, имеет полный доступ к системе.",
        "moderator": "Может редактировать данные книг.",
        "user": "Может оставлять рецензии.",
    }
    for name, description in roles.items():
        if not Role.query.filter_by(name=name).first():
            db.session.add(Role(name=name, description=description))

    for name in ["Роман", "Фантастика", "Детектив", "Научная литература", "История", "Поэзия"]:
        if not Genre.query.filter_by(name=name).first():
            db.session.add(Genre(name=name))

    db.session.flush()

    users = [
        ("admin", "Админов", "Админ", None, "admin"),
        ("moderator", "Модеров", "Модератор", None, "moderator"),
        ("user", "Иванов", "Иван", "Иванович", "user"),
    ]
    for login, last_name, first_name, middle_name, role_name in users:
        if not User.query.filter_by(login=login).first():
            db.session.add(
                User(
                    login=login,
                    password_hash=generate_password_hash("password", method="pbkdf2:sha256"),
                    last_name=last_name,
                    first_name=first_name,
                    middle_name=middle_name,
                    role=Role.query.filter_by(name=role_name).one(),
                )
            )


def main() -> None:
    app = create_app()
    with app.app_context():
        db.create_all()
        seed_reference_data()
        db.session.commit()
        print("Database initialized. Demo users: admin/password, moderator/password, user/password")


if __name__ == "__main__":
    main()
