import hashlib
import hmac
import os
import secrets
import sqlite3
import string
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Optional


DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "urls.db")

CODE_LENGTH = 6
CODE_ALPHABET = string.ascii_letters + string.digits
MAX_CODE_ATTEMPTS = 10
PBKDF2_ITERATIONS = 200_000

DEFAULT_PAGE_SIZE = 10
MAX_PAGE_SIZE = 100


@contextmanager
def get_db():
    """Соединение с БД: commit при успехе, rollback при ошибке, закрытие в конце."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")

    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Создание таблиц и обновление структуры старой базы."""
    with get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS urls (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                original_url TEXT NOT NULL,
                short_code TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL,
                clicks INTEGER NOT NULL DEFAULT 0,
                is_favorite INTEGER NOT NULL DEFAULT 0,
                UNIQUE (user_id, original_url),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS click_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url_id INTEGER NOT NULL,
                clicked_at TEXT NOT NULL,
                FOREIGN KEY (url_id) REFERENCES urls(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_click_history_url_id
            ON click_history(url_id);

            CREATE INDEX IF NOT EXISTS idx_click_history_clicked_at
            ON click_history(clicked_at);
            """
        )

# -------------------- Пользователи и пароли --------------------


def hash_password(password: str) -> str:
    """Хэш пароля формата salt$hash (PBKDF2-SHA256)."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS)
    return f"{salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Проверка пароля по сохранённому хэшу."""
    try:
        salt, hex_digest = stored.split("$", 1)
    except ValueError:
        return False

    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS)

    return hmac.compare_digest(digest.hex(), hex_digest)


def get_user_by_username(username: str) -> Optional[dict]:
    with get_db() as conn:
        row = conn.execute(
            "SELECT id, username, password FROM users WHERE username = ?",
            (username,)).fetchone()

    return dict(row) if row else None


def create_user(username: str, password: str) -> dict:
    """Создаёт пользователя. Если имя занято — ValueError."""
    try:
        with get_db() as conn:
            cur = conn.execute(
                "INSERT INTO users (username, password) VALUES (?, ?)",
                (username, hash_password(password)))
            user_id = cur.lastrowid

    except sqlite3.IntegrityError:
        raise ValueError("Пользователь с таким именем уже существует")

    return {"id": user_id, "username": username}


def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)

    with get_db() as conn:
        conn.execute(
            "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
            (token, user_id, datetime.now().isoformat(timespec="seconds")))

    return token


def get_user_by_token(token: str) -> Optional[dict]:
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT u.id, u.username
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = ?
            """,
            (token,)).fetchone()

    return dict(row) if row else None


def delete_session(token: str) -> None:
    with get_db() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))


# -------------------- Работа с URL --------------------

def find_url_by_user_and_original(user_id: int, original_url: str) -> Optional[dict]:
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM urls WHERE user_id = ? AND original_url = ?",
            (user_id, original_url)).fetchone()

    return dict(row) if row else None


def get_url_by_code(short_code: str) -> Optional[dict]:
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM urls WHERE short_code = ?",
            (short_code,)).fetchone()

    return dict(row) if row else None


def generate_short_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def create_url(user_id: int, original_url: str) -> tuple[dict, bool]:
    """
    Возвращает (запись, создана_ли_новая).
    Если у пользователя уже есть такой URL — возвращает существующую запись.
    """
    existing = find_url_by_user_and_original(user_id, original_url)

    if existing:
        return existing, False

    for _ in range(MAX_CODE_ATTEMPTS):
        code = generate_short_code()

        if get_url_by_code(code):
            continue

        try:
            with get_db() as conn:
                conn.execute(
                    """
                    INSERT INTO urls (
                        user_id, original_url, short_code, created_at, clicks
                    )
                    VALUES (?, ?, ?, ?, 0)
                    """,
                    (user_id, original_url, code, datetime.now().isoformat(timespec="seconds")))

        except sqlite3.IntegrityError:
            existing = find_url_by_user_and_original(user_id, original_url)

            if existing:
                return existing, False

            continue

        row = get_url_by_code(code)
        if row is None:
            raise RuntimeError("Не удалось получить созданную ссылку")

        return row, True


    raise RuntimeError("Не удалось сгенерировать уникальный короткий код")


def get_urls_by_user(user_id: int) -> list[dict]:
    """Получает все ссылки пользователя."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT * FROM urls 
            WHERE user_id = ? 
            ORDER BY id DESC
            """, 
            (user_id,)).fetchall()

    return [dict(row) for row in rows]


# -------------------- Поиск, сортировка и пагинация --------------------


def get_urls_page(user_id: int, search: str = "", sort_by: str = "newest", favorites_only: bool = False, page: int = 1, limit: int = DEFAULT_PAGE_SIZE) -> dict:
    """
    Получает страницу ссылок с поиском, сортировкой и фильтром избранного.
    Возвращает список ссылок и общее количество найденных записей.
    """

    # Защита от некорректных значений.
    page = max(1, page)
    limit = max(1, min(limit, MAX_PAGE_SIZE))

    # Разрешённые варианты сортировки.
    sort_options = {
        "newest": "created_at DESC, id DESC",
        "oldest": "created_at ASC, id ASC",
        "clicks_desc": "clicks DESC, id DESC",
        "clicks_asc": "clicks ASC, id ASC"
    }

    order_by = sort_options.get(sort_by, "id DESC")

    conditions = ["user_id = ?"]
    params: list[str | int] = [user_id]

    if search.strip():
        conditions.append("(original_url LIKE ? OR short_code LIKE ?)")
        search_value = f"%{search.strip()}%"
        params.extend([search_value, search_value])

    if favorites_only:
        conditions.append("is_favorite = 1")

    where_clause = " AND ".join(conditions)

    with get_db() as conn:
        # Считаем количество подходящих ссылок.
        total = conn.execute(f"SELECT COUNT(*) FROM urls WHERE {where_clause}", params).fetchone()[0]

        # Получаем только записи текущей страницы.
        offset = (page - 1) * limit

        rows = conn.execute(
            f"""
            SELECT * FROM urls
            WHERE {where_clause}
            ORDER BY {order_by}
            LIMIT ? OFFSET ?
            """,
            params + [limit, offset]).fetchall()

    return {
        "items": [dict(row) for row in rows],
        "total": total,
        "page": page,
        "limit": limit,
        "total_pages": (total + limit - 1) // limit
    }


# -------------------- Избранное --------------------


def set_url_favorite(url_id: int, user_id: int, is_favorite: bool) -> bool:
    """Изменяет состояние избранного. Возвращает True, если ссылка найдена."""
    with get_db() as conn:
        cur = conn.execute(
            """
            UPDATE urls
            SET is_favorite = ?
            WHERE id = ? AND user_id = ?
            """,
            (int(is_favorite), url_id, user_id))

        return cur.rowcount > 0


# -------------------- Переходы и статистика --------------------


def increment_clicks(url_id: int) -> None:
    """
    Увеличивает счётчик переходов и сохраняет дату перехода.
    Обе операции выполняются в одной транзакции.
    """
    with get_db() as conn:
        conn.execute(
            "UPDATE urls SET clicks = clicks + 1 WHERE id = ?",
            (url_id,))

        conn.execute(
            """
            INSERT INTO click_history (url_id, clicked_at)
            VALUES (?, ?)
            """,
            (url_id, datetime.now().isoformat(timespec="seconds")))


def get_url_stats(url_id: int) -> Optional[dict]:
    """Получает общую статистику и историю переходов по ссылке."""

    with get_db() as conn:
        url = conn.execute(
            "SELECT id, clicks FROM urls WHERE id = ?",
            (url_id,)).fetchone()

        if not url:
            return None


        
        real_clicks = conn.execute(
            """
            SELECT COUNT(*)
            FROM click_history
            WHERE url_id = ?
            """,
            (url_id,)).fetchone()[0]



        last_click = conn.execute(
            """
            SELECT MAX(clicked_at)
            FROM click_history
            WHERE url_id = ?
            """,
            (url_id,)).fetchone()[0]

        today = datetime.now().date()
        week_ago = today - timedelta(days=6)

        daily_rows = conn.execute(
            """
            SELECT DATE(clicked_at) AS click_date, COUNT(*) AS clicks
            FROM click_history
            WHERE url_id = ? AND DATE(clicked_at) >= ?
            GROUP BY DATE(clicked_at)
            ORDER BY click_date
            """,
            (url_id, week_ago.isoformat())).fetchall()

        history_rows = conn.execute(
            """
            SELECT clicked_at
            FROM click_history
            WHERE url_id = ?
            ORDER BY id DESC
            LIMIT 20
            """,
            (url_id,)).fetchall()

    daily_clicks = {
        (week_ago + timedelta(days=i)).isoformat(): 0
        for i in range(7)
    }

    for row in daily_rows:
        daily_clicks[row["click_date"]] = row["clicks"]

    clicks_last_7_days = sum(daily_clicks.values())

    return {
        "total_clicks": url["clicks"],
        "real_clicks": real_clicks,
        "last_clicked_at": last_click,
        "clicks_last_7_days": clicks_last_7_days,
        "daily_clicks": [{"date": date, "clicks": count} for date, count in daily_clicks.items()],
        "history": [row["clicked_at"] for row in history_rows]
    }


# -------------------- Удаление ссылок --------------------


def delete_url(url_id: int) -> bool:
    """Удаляет ссылку. История переходов удалится автоматически."""
    with get_db() as conn:
        cur = conn.execute(
            "DELETE FROM urls WHERE id = ?",
            (url_id,))

        return cur.rowcount > 0
