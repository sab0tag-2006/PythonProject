import os
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import RedirectResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

import database as db
from models import FavoriteUpdate, LoginRequest, MessageResponse, RegisterRequest, TokenResponse, UrlCreate, UrlInfo, UrlListResponse, UrlStatsResponse, UserOut

BASE_URL = os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")
#BASE_URL = os.getenv("BASE_URL", "http://5.144.99.81:8000").rstrip("/")

router = APIRouter()
bearer_scheme = HTTPBearer(auto_error=False)


def get_token(credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme)) -> str:
    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Требуется авторизация")
    return credentials.credentials


def get_current_user(token: str = Depends(get_token)) -> dict:
    user = db.get_user_by_token(token)

    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Сессия недействительна или отсутствует",
        )

    return user


def to_url_info(row: dict) -> UrlInfo:
    return UrlInfo(
        short_code=row["short_code"],
        short_url=f"{BASE_URL}/{row['short_code']}",
        original_url=row["original_url"],
        created_at=row["created_at"],
        clicks=row["clicks"],
        is_favorite=bool(row.get("is_favorite", 0)),
    )


def get_own_url_or_error(short_code: str, user: dict) -> dict:
    """404 — ссылки нет, 403 — ссылка принадлежит другому пользователю."""

    row = db.get_url_by_code(short_code)

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="Короткая ссылка не найдена",
        )

    if row["user_id"] != user["id"]:
        raise HTTPException(
            status_code=403,
            detail="Нет доступа к чужой ссылке",
        )

    return row


# ------------------------------------------------------------------
# Пользователи и авторизация
# ------------------------------------------------------------------

@router.post("/api/register", response_model=UserOut, status_code=201)
def register(data: RegisterRequest):
    try:
        user = db.create_user(data.username, data.password)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))

    return user


@router.post("/api/login", response_model=TokenResponse)
def login(data: LoginRequest):
    user = db.get_user_by_username(data.username.strip())

    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Пользователь не найден",
        )

    if not db.verify_password(data.password, user["password"]):
        raise HTTPException(
            status_code=401,
            detail="Неверный пароль",
        )

    token = db.create_session(user["id"])

    return TokenResponse(
        token=token,
        username=user["username"],
    )


@router.post("/api/logout", response_model=MessageResponse)
def logout(
    token: str = Depends(get_token),
    user: dict = Depends(get_current_user),
):
    db.delete_session(token)

    return MessageResponse(message="Вы вышли из системы")


# ------------------------------------------------------------------
# Создание и получение ссылок
# ------------------------------------------------------------------

@router.post("/api/urls", response_model=UrlInfo)
def create_short_url(
    data: UrlCreate,
    response: Response,
    user: dict = Depends(get_current_user),
):
    try:
        row, created = db.create_url(user["id"], data.url)
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))

    response.status_code = 201 if created else 200

    return to_url_info(row)


@router.get("/api/urls", response_model=UrlListResponse)
def list_urls(
    search: str = Query(default="", max_length=200),
    sort_by: Literal[
        "newest",
        "oldest",
        "clicks_desc",
        "clicks_asc",
    ] = "newest",
    favorites_only: bool = False,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=100),
    user: dict = Depends(get_current_user),
):
    result = db.get_urls_page(
        user_id=user["id"],
        search=search.strip(),
        sort_by=sort_by,
        favorites_only=favorites_only,
        page=page,
        limit=limit,
    )

    return UrlListResponse(
        items=[to_url_info(row) for row in result["items"]],
        total=result["total"],
        page=result["page"],
        limit=result["limit"],
        total_pages=result["total_pages"],
    )


@router.get("/api/urls/{short_code}", response_model=UrlInfo)
def url_info(
    short_code: str,
    user: dict = Depends(get_current_user),
):
    row = get_own_url_or_error(short_code, user)

    return to_url_info(row)


# ------------------------------------------------------------------
# Избранное
# ------------------------------------------------------------------

@router.patch(
    "/api/urls/{short_code}/favorite",
    response_model=UrlInfo,
)
def update_favorite(
    short_code: str,
    data: FavoriteUpdate,
    user: dict = Depends(get_current_user),
):
    row = get_own_url_or_error(short_code, user)

    updated = db.set_url_favorite(
        url_id=row["id"],
        user_id=user["id"],
        is_favorite=data.is_favorite,
    )

    if not updated:
        raise HTTPException(
            status_code=404,
            detail="Не удалось обновить избранное",
        )

    updated_row = db.get_url_by_code(short_code)

    if updated_row is None:
        raise HTTPException(
            status_code=404,
            detail="Ссылка не найдена после обновления",
        )

    return to_url_info(updated_row)


# ------------------------------------------------------------------
# Статистика переходов
# ------------------------------------------------------------------

@router.get(
    "/api/urls/{short_code}/stats",
    response_model=UrlStatsResponse,
)
def url_stats(
    short_code: str,
    user: dict = Depends(get_current_user),
):
    row = get_own_url_or_error(short_code, user)

    stats = db.get_url_stats(row["id"])

    if stats is None:
        raise HTTPException(
            status_code=404,
            detail="Статистика не найдена",
        )

    return stats


# ------------------------------------------------------------------
# Удаление ссылок
# ------------------------------------------------------------------

@router.delete(
    "/api/urls/{short_code}",
    response_model=MessageResponse,
)
def delete_short_url(
    short_code: str,
    user: dict = Depends(get_current_user),
):
    row = get_own_url_or_error(short_code, user)

    if not db.delete_url(row["id"]):
        raise HTTPException(
            status_code=404,
            detail="Ссылка уже удалена",
        )

    return MessageResponse(message="Ссылка удалена")


# ------------------------------------------------------------------
# Служебные маршруты
# ------------------------------------------------------------------

@router.get("/health")
def health():
    return {"status": "ok"}


# Должен быть объявлен последним, чтобы не перекрывать остальные маршруты.
@router.get("/{short_code}")
def redirect_to_original(short_code: str):
    row = db.get_url_by_code(short_code)

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="Короткая ссылка не найдена",
        )

    # Увеличиваем общий счётчик и записываем дату перехода в историю.
    db.increment_clicks(row["id"])

    return RedirectResponse(
        url=row["original_url"],
        status_code=307,
    )
