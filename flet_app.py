import asyncio
from datetime import datetime
from typing import Any

import flet as ft
import httpx


#API_URL = "http://5.144.99.81:8000"
API_URL = "http://127.0.0.1:8000" 


# ------------------------------------------------------------------
# Основное приложение
# ------------------------------------------------------------------

def main(page: ft.Page):

    page.title = "Сервис сокращения URL"
    page.padding = 20
    page.scroll = ft.ScrollMode.AUTO
    page.horizontal_alignment = ft.CrossAxisAlignment.CENTER

    client = httpx.AsyncClient(
        timeout=httpx.Timeout(10.0),
        limits=httpx.Limits(
            max_connections=20,
            max_keepalive_connections=10,
        ),
    )

    refresh_lock = asyncio.Lock()

    state: dict[str, Any] = {
        "token": None,
        "username": None,
        "page": 1,
        "limit": 10,
        "total_pages": 1,
        "search": "",
        "sort_by": "newest",
        "favorites_only": False,
    }

    # ------------------------------------------------------------------
    # Работа с API
    # ------------------------------------------------------------------

    async def api_request(
        method: str,
        path: str,
        token: str | None = None,
        json: dict[str, Any] | None = None,
        params: dict[str, str | int | bool] | None = None,
    ) -> tuple[int, dict[str, Any]]:

        headers = ({"Authorization": f"Bearer {token}"} if token else {})

        try:
            response = await client.request(method, API_URL + path, headers=headers, json=json, params=params,)

        except httpx.RequestError:
            return 0, {"detail": "Не удалось подключиться к серверу"}

        try:
            data = response.json()
        except ValueError:
            data = {}

        return response.status_code, data

    # ------------------------------------------------------------------
    # Вспомогательные функции
    # ------------------------------------------------------------------

    def format_date(value: str | None) -> str:
        if not value:
            return "Нет данных"

        try:
            return datetime.fromisoformat(value).strftime("%d.%m.%Y %H:%M")
        except (ValueError, TypeError):
            return value

    def error_text(msg: str = "") -> ft.Text:
        return ft.Text(msg, color=ft.Colors.RED)

    def go_to_login(msg: str = ""):
        state["token"] = None
        state["username"] = None
        show_login(msg)

    # ------------------------------------------------------------------
    # Вход
    # ------------------------------------------------------------------

    def show_login(message: str = "", ok: bool = False):

        page.controls.clear()

        username = ft.TextField(label="Имя пользователя", width=320,)

        password = ft.TextField(label="Пароль", password=True, can_reveal_password=True, width=320,)

        status = ft.Text(message, color=ft.Colors.GREEN if ok else ft.Colors.RED,)

        async def do_login(e):

            code, data = await api_request(
                "POST",
                "/api/login",
                json={
                    "username": username.value or "",
                    "password": password.value or "",
                },
            )

            if code == 200:
                state["token"] = data["token"]
                state["username"] = data["username"]

                await show_dashboard()
                return

            status.value = data.get(
                "detail",
                "Ошибка входа",
            )

            page.update()

        password.on_submit = do_login

        page.add(
            ft.Container(
                width=380,
                padding=20,
                content=ft.Column(
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Text("Вход", size=26, weight=ft.FontWeight.BOLD,),
                        username,
                        password,
                        status,
                        ft.Button("Войти", on_click=do_login, width=320,),
                        ft.Text("Нет аккаунта?"),
                        ft.Button("Регистрация", on_click=lambda e: show_register(), width=320,),
                    ],
                ),
            )
        )

        page.update()

    # ------------------------------------------------------------------
    # Регистрация
    # ------------------------------------------------------------------

    def show_register():

        page.controls.clear()

        username = ft.TextField(label="Имя пользователя", width=320,)

        password = ft.TextField(label="Пароль", password=True, can_reveal_password=True, width=320,)

        repeat = ft.TextField(label="Повтор пароля", password=True, can_reveal_password=True,width=320,)

        status = error_text()

        async def do_register(e):

            code, data = await api_request(
                "POST",
                "/api/register",
                json={
                    "username": username.value or "",
                    "password": password.value or "",
                    "password_repeat": repeat.value or "",
                },
            )

            if code == 201:
                show_login("Регистрация прошла успешно. Теперь войдите.", ok=True,)
                return

            status.value = data.get("detail", "Ошибка регистрации",)

            page.update()

        repeat.on_submit = do_register

        page.add(
            ft.Container(
                width=380,
                padding=20,
                content=ft.Column(
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Text("Регистрация", size=26, weight=ft.FontWeight.BOLD,),
                        username,
                        password,
                        repeat,
                        status,
                        ft.Button("Зарегистрироваться", on_click=do_register, width=320,),
                        ft.Button("Назад", on_click=lambda e: show_login(), width=320,),
                    ],
                ),
            )
        )

        page.update()

    # ------------------------------------------------------------------
    # Личный кабинет
    # ------------------------------------------------------------------

    async def show_dashboard():

        page.controls.clear()

        url_field = ft.TextField(label="URL", hint_text="https://example.com/long/address", expand=True,)

        status = error_text()

        result = ft.Text("", selectable=True, color=ft.Colors.GREEN, weight=ft.FontWeight.BOLD,)

        links_column = ft.Column(spacing=10)

        search_field = ft.TextField(label="Поиск", hint_text="Введите URL или короткий код", expand=True,)

        sort_dropdown = ft.Dropdown(label="Сортировка", width=220, value="newest",
            options=[
                ft.DropdownOption(key="newest", text="Сначала новые",),
                ft.DropdownOption(key="oldest", text="Сначала старые",),
                ft.DropdownOption(key="clicks_desc", text="По популярности",),
                ft.DropdownOption(key="clicks_asc", text="По возрастанию переходов",),
            ],
        )

        favorites_checkbox = ft.Checkbox(label="Только избранные", value=False,)

        page_label = ft.Text("Страница 1 из 1")

        previous_button = ft.Button("Назад", disabled=True,)

        next_button = ft.Button("Вперёд", disabled=True,)

        # --------------------------------------------------------------
        # Загрузка ссылок
        # --------------------------------------------------------------

        async def refresh_links():

            async with refresh_lock:

                while True:

                    code, data = await api_request(
                        "GET",
                        "/api/urls",
                        token=state["token"],
                        params={
                            "search": state["search"],
                            "sort_by": state["sort_by"],
                            "favorites_only": state["favorites_only"],
                            "page": state["page"],
                            "limit": state["limit"],
                        },
                    )

                    if code == 401:
                        go_to_login("Сессия истекла, войдите снова")
                        return

                    if code != 200:
                        status.value = data.get("detail", "Не удалось загрузить ссылки",)
                        page.update()
                        return

                    state["total_pages"] = max(1, int(data["total_pages"]),)

                    if state["page"] > state["total_pages"]:
                        state["page"] = state["total_pages"]
                        continue

                    break

                links: list[dict[str, Any]] = data["items"]

                if links:
                    links_column.controls = [make_card(item) for item in links]

                else:
                    if state["favorites_only"]:
                        message = "В избранном пока нет ссылок"
                    elif state["search"]:
                        message = "Ничего не найдено"
                    else:
                        message = "Пока нет ссылок"

                    links_column.controls = [ft.Text(message, italic=True)]

                page_label.value = (
                    f"Страница {state['page']} из "
                    f"{state['total_pages']} "
                    f"(всего ссылок: {data['total']})"
                )

                previous_button.disabled = state["page"] <= 1

                next_button.disabled = (state["page"] >= state["total_pages"])

                status.value = ""

                page.update()

        # --------------------------------------------------------------
        # Поиск и фильтрация
        # --------------------------------------------------------------
        async def show_all_filtered_links(e):
            await apply_filters()

            code, data = await api_request(
                            "GET",
                            "/api/urls",
                            token=state["token"],
                            params={
                                "search": state["search"],
                                "sort_by": state["sort_by"],
                                "favorites_only": state["favorites_only"],
                                "page": 1,
                                "limit": 100,
                            },
                        )
            
            if code == 401:
                go_to_login("Сессия истекла, войдите снова")
                return

            if code != 200:
                detail = data.get("detail", "Не удалось загрузить ссылки")
                if isinstance(detail, list):
                    detail = str(detail)
                status.value = detail
                page.update()
                return
            
            links = data.get("items", []) if isinstance(data, dict) else []
            links_text = "\n".join([f"{item.get('short_url', '')} | {item.get('original_url', '')}" for item in links])

            with open("my_links_sorted.txt", "w", encoding="utf-8") as f:
                f.write(links_text + "\n")
            
            if not links_text:
                links_text = "Нет ссылок по текущим фильтрам"

            dialog_content = ft.Column(
                tight=True,
                scroll=ft.ScrollMode.AUTO,
                height=400,
                controls=[
                    ft.Text(f"Всего найдено: {len(links)}", weight=ft.FontWeight.BOLD),
                    ft.TextField(
                        value=links_text,
                        multiline=True,
                        read_only=True,
                        min_lines=10,
                        max_lines=15,
                    ),
                ],
            )

            dialog = ft.AlertDialog(
                modal=True,
                title=ft.Text("Все ссылки по фильтрам"),
                content=dialog_content,
                actions=[ft.Button("Закрыть", on_click=lambda e: close_dialog(dialog))],
            )

            page.show_dialog(dialog)



        async def apply_filters(e=None):

            state["search"] = search_field.value or ""

            state["sort_by"] = (sort_dropdown.value or "newest")

            state["favorites_only"] = (favorites_checkbox.value or False)

            state["page"] = 1

            await refresh_links()

        search_field.on_submit = apply_filters
        sort_dropdown.on_select = apply_filters
        favorites_checkbox.on_change = apply_filters

        # --------------------------------------------------------------
        # Переключение страниц
        # --------------------------------------------------------------

        async def previous_page(e):

            if state["page"] > 1:
                state["page"] -= 1
                await refresh_links()

        async def next_page(e):

            if state["page"] < state["total_pages"]:
                state["page"] += 1
                await refresh_links()

        previous_button.on_click = previous_page
        next_button.on_click = next_page

        # --------------------------------------------------------------
        # Статистика
        # --------------------------------------------------------------

        def close_dialog(dialog=None):
            page.pop_dialog()

        async def show_stats(short_code: str):

            code, data = await api_request(
                "GET",
                f"/api/urls/{short_code}/stats",
                token=state["token"],
            )

            if code == 401:
                go_to_login("Сессия истекла, войдите снова")
                return

            if code != 200:
                status.value = data.get("detail", "Не удалось загрузить статистику",)
                page.update()
                return

            daily_clicks: list[dict[str, Any]] = data.get("daily_clicks", [],)

            max_clicks = max([int(item["clicks"]) for item in daily_clicks] + [1])

            chart_columns: list[ft.Control] = []

            for item in daily_clicks:

                clicks = int(item["clicks"])
                date = str(item["date"])

                bar_height = max(3, clicks / max_clicks * 110,)

                chart_columns.append(
                    ft.Column(horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=5,
                        controls=[
                            ft.Text(str(clicks), size=11),
                            ft.Container(width=28, height=bar_height, bgcolor=ft.Colors.BLUE, border_radius=4,),
                            ft.Text(datetime.strptime(date, "%Y-%m-%d",).strftime("%d.%m"), size=11,),
                        ],
                    )
                )

            if not chart_columns:
                chart_columns = [ft.Text("Нет данных")]

            history: list[str] = data.get("history", [],)

            if history:
                history_controls: list[ft.Control] = [ft.Text(format_date(value), size=13) for value in history]
            else:
                history_controls = [ft.Text("Переходов пока не было", italic=True,)]

            dialog_content = ft.Column(
                tight=True,
                scroll=ft.ScrollMode.AUTO,
                height=430,
                controls=[
                    ft.Text(f"Статистика: {short_code}", size=20, weight=ft.FontWeight.BOLD,),
                    ft.Text(f"Всего переходов: {data['total_clicks']}"),
                    ft.Text(f"Реальных переходов: {data.get('real_clicks', 0)}"),
                    ft.Text(f"За последние 7 дней: "f"{data['clicks_last_7_days']}"),
                    ft.Text(f"Последний переход: "f"{format_date(data.get('last_clicked_at'))}"),
                    ft.Divider(),
                    ft.Text("Активность за 7 дней", weight=ft.FontWeight.BOLD, ),
                    ft.Row(alignment=ft.MainAxisAlignment.SPACE_AROUND, vertical_alignment=ft.CrossAxisAlignment.END, controls=chart_columns,),
                    ft.Divider(),
                    ft.Text("Последние переходы", weight=ft.FontWeight.BOLD, ),
                    *history_controls,
                ],
            )

            dialog = ft.AlertDialog(
                modal=True,
                title=ft.Text("Статистика ссылок"),
                content=dialog_content,
                actions=[ft.Button("Закрыть", on_click=lambda e: close_dialog(dialog),),],
            )

            page.show_dialog(dialog)

        # --------------------------------------------------------------
        # Карточка ссылки
        # --------------------------------------------------------------

        def make_card(item: dict[str, Any]) -> ft.Control:

            actions = ft.Row()

            async def open_link(e):
                await ft.UrlLauncher().launch_url(item["short_url"])

            async def open_stats(e):
                await show_stats(item["short_code"])

            async def delete_link(e):

                code, data = await api_request(
                    "DELETE",
                    f"/api/urls/{item['short_code']}",
                    token=state["token"],
                )

                if code == 401:
                    go_to_login("Сессия истекла, войдите снова")
                    return

                if code != 200:
                    status.value = data.get("detail", "Не удалось удалить ссылку",)
                    page.update()
                    return

                status.value = ""
                result.value = ""

                await refresh_links()

            def show_buttons(e=None, update=True):

                actions.controls = [
                    ft.Button("Открыть", on_click=open_link,),
                    ft.Button("Статистика", on_click=open_stats,),
                    ft.Button("Удалить", on_click=show_confirm,),
                ]
                
                if update:
                    page.update()

            def show_confirm(e):

                actions.controls = [
                    ft.Text("Удалить ссылку?"),
                    ft.Button("Да", on_click=delete_link,),
                    ft.Button("Нет",on_click=show_buttons,),
                ]

                page.update()

            async def toggle_favorite(e):

                new_value = not item["is_favorite"]

                code, data = await api_request(
                    "PATCH",
                    f"/api/urls/{item['short_code']}/favorite",
                    token=state["token"],
                    json={
                        "is_favorite": new_value
                    },
                )

                if code == 401:
                    go_to_login("Сессия истекла, войдите снова")
                    return

                if code != 200:
                    status.value = data.get("detail", "Не удалось изменить избранное",)
                    page.update()
                    return

                await refresh_links()

            favorite_button = ft.Button(
                "★ Убрать из избранного"
                if item["is_favorite"]
                else "☆ В избранное",
                on_click=toggle_favorite,
            )

            show_buttons(update=False)

            return ft.Container(
                padding=12,
                border=ft.Border.all(
                    1,
                    ft.Colors.OUTLINE,
                ),
                border_radius=8,
                content=ft.Column(
                    spacing=4,
                    controls=[
                        ft.Row(alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                                controls=[
                                    ft.Text("Исходный URL:",size=12, color=ft.Colors.OUTLINE,),
                                    favorite_button,
                                ],
                        ),
                        ft.Text(item["original_url"], selectable=True,),
                        ft.Text("Короткая ссылка:", size=12, color=ft.Colors.OUTLINE,),
                        ft.Text(item["short_url"], selectable=True, weight=ft.FontWeight.BOLD,),
                        ft.Text(f"Создана: {format_date(item['created_at'])}"),
                        ft.Text(f"Переходов: {item['clicks']}"),
                        actions,
                    ],
                ),
            )

        # --------------------------------------------------------------
        # Создание ссылки
        # --------------------------------------------------------------

        async def create_link(e):

            status.value = ""
            result.value = ""

            code, data = await api_request(
                "POST",
                "/api/urls",
                token=state["token"],
                json={
                    "url": url_field.value or ""
                },
            )

            if code == 401:
                go_to_login("Сессия истекла, войдите снова")
                return

            if code in (200, 201):

                prefix = ("Создана ссылка" if code == 201 else "Такая ссылка уже есть")

                result.value = (f"{prefix}: {data['short_url']}")

                url_field.value = ""

                search_field.value = ""
                favorites_checkbox.value = False

                state["search"] = ""
                state["favorites_only"] = False
                state["page"] = 1

                await refresh_links()
                return

            status.value = data.get("detail", "Ошибка создания ссылки",)

            page.update()

        # --------------------------------------------------------------
        # Выход
        # --------------------------------------------------------------

        async def do_logout(e):

            await api_request("POST", "/api/logout", token=state["token"],)

            go_to_login()

        url_field.on_submit = create_link

        # --------------------------------------------------------------
        # Размещение элементов интерфейса
        # --------------------------------------------------------------

        page.add(
            ft.Container(
                width=800,
                content=ft.Column(
                    spacing=12,
                    controls=[
                        ft.Row(
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            controls=[
                                ft.Text("Мои ссылки", size=26, weight=ft.FontWeight.BOLD,),
                                ft.Text(f"Пользователь: {state['username']}"),
                            ],
                        ),

                        ft.Row(
                            controls=[
                                url_field,
                                ft.Button("Сократить", on_click=create_link,),
                            ],
                        ),

                        status,
                        result,

                        ft.Divider(),

                        ft.Text("Управление ссылками", size=18, weight=ft.FontWeight.BOLD,),

                        ft.Row(
                            controls=[
                                search_field,
                                ft.Button("Найти", on_click=apply_filters,),
                            ],
                        ),



                        ft.Row(
                            wrap=True,
                            controls=[
                                sort_dropdown,
                                favorites_checkbox,
                                ft.Button("Вывести список коротких ссылок", on_click=show_all_filtered_links),
                            ],
                        ),
                        
                        links_column,

                        ft.Divider(),

                        ft.Row(
                            alignment=ft.MainAxisAlignment.CENTER,
                            controls=[
                                previous_button,
                                page_label,
                                next_button,
                            ],
                        ),

                        ft.Divider(),

                        ft.Row(
                            controls=[
                                ft.Button("Обновить", on_click=refresh_links,),
                                ft.Button("Выйти", on_click=do_logout,),
                            ],
                        ),
                    ],
                ),
            )
        )

        page.update()

        await refresh_links()

    # ------------------------------------------------------------------
    # Закрытие HTTP-клиента при отключении страницы
    # ------------------------------------------------------------------

    async def on_disconnect(e):
        await client.aclose()

    page.on_disconnect = on_disconnect

    # ------------------------------------------------------------------
    # Запуск экрана входа
    # ------------------------------------------------------------------

    show_login()


# ------------------------------------------------------------------
# Запуск приложения
# ------------------------------------------------------------------

if __name__ == "__main__":
    
    
    """
    ft.run(
        main,
        view=ft.AppView.WEB_BROWSER,
        host="0.0.0.0",
        port=30000
    )
    """

    ft.run(main, view=ft.AppView.WEB_BROWSER,)