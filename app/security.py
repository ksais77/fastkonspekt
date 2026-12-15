# Защита данных: ограничения на входе, чистка имён файлов, заголовки безопасности.
#
# Документы пользователей не сохраняются на диск: файл читается в памяти,
# из него берётся текст, и после ответа файл исчезает.

import os
import re

from fastapi import HTTPException, UploadFile
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.limits import MAX_FILE_BYTES, MAX_FILENAME_LEN

CHUNK = 1024 * 1024
# Запас на служебные части multipart-запроса (границы, имена полей).
MAX_REQUEST_BYTES = MAX_FILE_BYTES + 256 * 1024
TOO_BIG = f"Файл слишком большой: допустимо не больше {MAX_FILE_BYTES // 1024 // 1024} МБ."


async def read_upload(file: UploadFile) -> bytes:
    """Читает файл кусками и останавливается, как только лимит превышен."""
    data = bytearray()
    while chunk := await file.read(CHUNK):
        data += chunk
        if len(data) > MAX_FILE_BYTES:
            raise HTTPException(status_code=413, detail=TOO_BIG)
    return bytes(data)


def safe_filename(name: str | None) -> str:
    """Имя файла только для показа и расширения: без пути, управляющих символов и длинных хвостов."""
    name = (name or "").replace("\\", "/").split("/")[-1]       # ../../etc/passwd -> passwd
    name = re.sub(r"[\x00-\x1f\x7f<>\"|?*:]", "", name).strip(" .")
    if not name:
        return "document"
    if len(name) > MAX_FILENAME_LEN:
        stem, extension = os.path.splitext(name)
        name = stem[: MAX_FILENAME_LEN - len(extension)] + extension
    return name


class SecurityMiddleware(BaseHTTPMiddleware):
    """Отсекает слишком большие запросы до разбора и добавляет защитные заголовки."""

    async def dispatch(self, request, call_next):
        length = request.headers.get("content-length", "")
        if length.isdigit() and int(length) > MAX_REQUEST_BYTES:
            response = JSONResponse({"detail": TOO_BIG}, status_code=413)
        else:
            response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' https://unpkg.com; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src https://fonts.gstatic.com; "
            "img-src 'self' data:; "
            "frame-ancestors 'none'"
        )
        return response
