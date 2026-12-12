from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator, model_validator


# ------------------------------------------------------------------
# Регистрация и авторизация
# ------------------------------------------------------------------

class RegisterRequest(BaseModel):
    username: str
    password: str
    password_repeat: str

    @field_validator("username")
    @classmethod
    def username_not_empty(cls, v: str) -> str:
        v = v.strip()

        if not v:
            raise ValueError("Имя пользователя не должно быть пустым")

        return v

    @field_validator("password")
    @classmethod
    def password_not_empty(cls, v: str) -> str:
        if not v:
            raise ValueError("Пароль не должен быть пустым")

        return v

    @model_validator(mode="after")
    def passwords_match(self):
        if self.password != self.password_repeat:
            raise ValueError("Пароли не совпадают")

        return self


class LoginRequest(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    id: int
    username: str


class TokenResponse(BaseModel):
    token: str
    username: str


# ------------------------------------------------------------------
# Работа с URL
# ------------------------------------------------------------------

class UrlCreate(BaseModel):
    url: str

    @field_validator("url")
    @classmethod
    def url_valid(cls, v: str) -> str:
        v = v.strip()

        if not v:
            raise ValueError("URL не указан")

        parsed = urlparse(v)

        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("Некорректный URL (нужен адрес вида https://example.com)")

        if len(v) > 2048:
            raise ValueError("URL слишком длинный")

        return v


class UrlInfo(BaseModel):
    short_code: str
    short_url: str
    original_url: str
    created_at: str
    clicks: int
    real_clicks: int = 0
    is_favorite: bool = False


class UrlListResponse(BaseModel):
    items: list[UrlInfo]
    total: int
    page: int
    limit: int
    total_pages: int


# ------------------------------------------------------------------
# Избранное
# ------------------------------------------------------------------

class FavoriteUpdate(BaseModel):
    is_favorite: bool


# ------------------------------------------------------------------
# Статистика
# ------------------------------------------------------------------

class DailyClicks(BaseModel):
    date: str
    clicks: int


class UrlStatsResponse(BaseModel):
    total_clicks: int
    real_clicks: int
    clicks_last_7_days: int
    last_clicked_at: str | None
    daily_clicks: list[DailyClicks]
    history: list[str]


# ------------------------------------------------------------------
# Общие ответы
# ------------------------------------------------------------------

class MessageResponse(BaseModel):
    message: str
