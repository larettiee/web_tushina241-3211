# Электронная библиотека, вариант 4

Flask-приложение для задания АИС «Электронная библиотека».

Работу выполнила: Тушина Валерия Николаевна, группа 241-3211.
Индивидуальный вариант: 4, функциональность учёта истории посещений.

## Запуск

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python init_db.py
.venv/bin/python run.py
```

После запуска приложение будет доступно по адресу `http://127.0.0.1:5000`.

## Тестовые пользователи

Все тестовые пользователи создаются командой `init_db.py`, пароль у всех: `password`.

| Логин | Роль |
| --- | --- |
| `admin` | администратор |
| `moderator` | модератор |
| `user` | пользователь |

## Настройки

По умолчанию используется SQLite-файл `instance/library.sqlite3`.
Для MySQL можно передать строку подключения через переменную окружения `DATABASE_URL`, например:

```bash
DATABASE_URL='mysql+pymysql://user:password@localhost/library_db' .venv/bin/python run.py
```

Подпись в шаблоне задаётся переменными `STUDENT_GROUP` и `STUDENT_NAME`.
