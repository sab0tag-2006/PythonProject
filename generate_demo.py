import random
from datetime import datetime, timedelta

import database


DEMO_USERNAME = "demo"
DEMO_PASSWORD = "demo12345"


URLS = [
    "https://docs.python.org/3/library/asyncio-task.html#task-groups",
    "https://docs.python.org/3/library/sqlite3.html#sqlite3.Connection.execute",
    "https://docs.python.org/3/library/hashlib.html#key-derivation",
    "https://docs.python.org/3/library/datetime.html#datetime.datetime.fromisoformat",
    "https://docs.python.org/3/library/secrets.html#secrets.token_urlsafe",
    "https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/",
    "https://fastapi.tiangolo.com/tutorial/sql-databases/",
    "https://fastapi.tiangolo.com/advanced/async-tests/",
    "https://fastapi.tiangolo.com/tutorial/response-model/",
    "https://fastapi.tiangolo.com/tutorial/dependencies/",
    "https://github.com/fastapi/fastapi/tree/master/docs/en/docs/tutorial",
    "https://github.com/python/cpython/tree/main/Lib/test",
    "https://github.com/sqlalchemy/sqlalchemy/tree/main/lib/sqlalchemy/orm",
    "https://github.com/pallets/flask/tree/main/examples/tutorial",
    "https://github.com/encode/starlette/tree/master/starlette/middleware",
    "https://flet.dev/docs/controls/charts/bar-chart/",
    "https://flet.dev/docs/controls/layout/row/",
    "https://flet.dev/docs/controls/material/alertdialog/",
    "https://flet.dev/docs/controls/navigation/navigation-bar/",
    "https://flet.dev/docs/cookbook/authentication/",
    "https://docs.sqlalchemy.org/en/20/orm/queryguide/select.html",
    "https://docs.sqlalchemy.org/en/20/tutorial/orm_related_objects.html",
    "https://docs.sqlalchemy.org/en/20/core/connections.html",
    "https://www.sqlite.org/lang_select.html#orderby",
    "https://www.sqlite.org/foreignkeys.html#fk_actions",
    "https://www.sqlite.org/lang_createindex.html",
    "https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/301",
    "https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/404",
    "https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Location",
    "https://developer.mozilla.org/en-US/docs/Web/API/URLSearchParams",
    "https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/",
    "https://docs.docker.com/engine/storage/volumes/",
    "https://docs.github.com/en/actions/writing-workflows/quickstart",
    "https://docs.github.com/en/repositories/working-with-files/managing-files/editing-files",
    "https://git-scm.com/docs/git-commit",
    "https://git-scm.com/docs/git-branch",
    "https://www.postgresql.org/docs/current/tutorial-transactions.html",
    "https://www.postgresql.org/docs/current/indexes-intro.html",
    "https://redis.io/docs/latest/develop/data-types/strings/",
    "https://www.rabbitmq.com/tutorials/tutorial-one-python",
]



def get_demo_user():
    user = database.get_user_by_username(DEMO_USERNAME)

    if user:
        print(f"Используется существующий пользователь: {DEMO_USERNAME}")
        return user

    user = database.create_user(DEMO_USERNAME, DEMO_PASSWORD)

    print(f"Создан пользователь: {DEMO_USERNAME}")
    return user


def generate_click_history(url_id: int, clicks: int, rng: random.Random):
    now = datetime.now()

    history = []

    for _ in range(clicks):
        seconds_ago = rng.randint(0, 7 * 24 * 60 * 60)
        clicked_at = now - timedelta(seconds=seconds_ago)

        history.append(
            (url_id, clicked_at.isoformat(timespec="seconds"))
        )

    return history


def main():
    database.init_db()

    rng = random.Random()

    user = get_demo_user()
    user_id = user["id"]

    created_count = 0
    skipped_count = 0
    total_clicks = 0

    for original_url in URLS:
        url, is_new = database.create_url(user_id, original_url)

        if not is_new:
            skipped_count += 1
            continue

        clicks = rng.randint(0, 500)
        is_favorite = rng.choice([0, 0, 0, 1])

        created_at = datetime.now() - timedelta(
            days=rng.randint(0, 30),
            hours=rng.randint(0, 23),
            minutes=rng.randint(0, 59)
        )

        history = generate_click_history(url["id"], clicks, rng)

        with database.get_db() as conn:
            conn.execute(
                """
                UPDATE urls
                SET clicks = ?,
                    is_favorite = ?,
                    created_at = ?
                WHERE id = ?
                """,
                (
                    clicks,
                    is_favorite,
                    created_at.isoformat(timespec="seconds"),
                    url["id"]
                )
            )

            if history:
                conn.executemany(
                    """
                    INSERT INTO click_history (url_id, clicked_at)
                    VALUES (?, ?)
                    """,
                    history
                )

        created_count += 1
        total_clicks += clicks

    print("\nГенерация завершена!")
    print(f"Новых ссылок: {created_count}")
    print(f"Пропущено существующих: {skipped_count}")
    print(f"Сгенерировано переходов: {total_clicks}")
    print(f"Пользователь: {DEMO_USERNAME}")
    print(f"Пароль: {DEMO_PASSWORD}")


if __name__ == "__main__":
    main()
