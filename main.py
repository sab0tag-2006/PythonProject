from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

import database
from api import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    database.init_db()
    yield


app = FastAPI(title="Сервис URL", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    """Ошибки валидации как 400 ошибка"""
    errors = exc.errors()
    if errors:
        err = errors[0]
        if err.get("type") == "missing":
            field = err["loc"][-1]
            message = f"Отсутствует обязательное поле: {field}"
        else:
            message = str(err.get("msg", "Некорректные данные"))
            message = message.removeprefix("Value error, ")
    else:
        message = "Некорректные данные"
    return JSONResponse(status_code=400, content={"detail": message})


app.include_router(router)


if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000)
