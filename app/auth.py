
from functools import lru_cache
import re

import bcrypt

from app.db.database import get_connection


@lru_cache(maxsize=1)
def ensure_auth_schema():
    """Безопасно добавляет имя пользователя в существующую таблицу."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM users LIMIT 0")
            if any(col.name == "name" for col in cur.description):
                return
            cur.execute("""
                ALTER TABLE users
                ADD COLUMN IF NOT EXISTS name VARCHAR(100)
            """)
        conn.commit()


def validate_registration(name: str, email: str, password: str, password_confirm: str):
    name = name.strip()
    email = email.strip().lower()

    if "\x00" in name + email or not name or len(name) > 100:
        return None, "Укажи имя длиной до 100 символов."

    if len(email) > 255 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return None, "Укажи корректный адрес электронной почты."

    if len(password) < 8:
        return None, "Пароль должен содержать не менее 8 символов."

    if len(password.encode("utf-8")) > 72:
        return None, "Пароль слишком длинный."

    if password != password_confirm:
        return None, "Пароли не совпадают."

    return (name, email), None


def register_user(name: str, email: str, password: str):
    password_hash = bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt()
    ).decode("utf-8")

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO users (name, email, password_hash)
                SELECT %s, %s, %s WHERE NOT EXISTS (SELECT 1 FROM users WHERE lower(email) = %s)
                ON CONFLICT (email) DO NOTHING
                RETURNING id, name, email
                """,
                (name, email, password_hash, email)
            )
            user = cur.fetchone()
        conn.commit()

    return user


def authenticate_user(email: str, password: str):
    email = email.strip().lower()

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, name, email, password_hash
                FROM users
                WHERE lower(email) = %s
                """,
                (email,)
            )
            user = cur.fetchone()

    if not user:
        return None

    try:
        valid = bcrypt.checkpw(
            password.encode("utf-8"),
            user[3].encode("utf-8")
        )
    except (ValueError, TypeError):
        return None

    if not valid:
        return None

    return {
        "id": user[0],
        "name": user[1],
        "email": user[2],
    }
