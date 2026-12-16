# Слой API: принимает запросы и отдаёт ответы.
# Здесь только склейка слоёв, своей логики в этом файле нет.
 
import time
import secrets
import os
import psycopg
from typing import Literal
from fastapi.responses import RedirectResponse, JSONResponse
from starlette.middleware.sessions import SessionMiddleware
 
import httpx
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
 
from app import extract, llm, storage, auth
 
app = FastAPI(title="FastКонспект")
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="app/templates")
 
 
class TextIn(BaseModel):
    text: str
    length: str = "short"
    structure: str = "theses"
 
def summarize_or_error(
    text: str,
    length: str = "short",
    structure: str = "theses",
    headings: list[dict] | None = None,
) -> str:
    """Общая проверка и вызов модели для файла и для текста."""
    if not text.strip():
        raise HTTPException(status_code=400, detail="Пустой текст")
    try:
        return llm.summarize(text, length, structure, headings)
    except llm.InputError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except httpx.HTTPError as error:
        print("Ошибка Ollama:", repr(error), flush=True)
        raise HTTPException(
            status_code=503, detail="Сервис не отвечает, повторите позже"
        )
def extract_or_error(filename: str, data: bytes) -> str:
    """Достаёт текст из файла; понятную ошибку отдаёт пользователю как 400."""
    try:
        return extract.extract_text(filename, data)
    except extract.ExtractError as error:
        raise HTTPException(status_code=400, detail=str(error))
 
 
def headings_or_empty(filename: str, data: bytes) -> list[dict]:
    """Заголовки нужны для качества конспекта, но сбой поиска не должен его ломать."""
    try:
        return extract.extract_headings(filename, data)
    except Exception as error:
        print("Не удалось найти заголовки:", repr(error), flush=True)
        return []
 
 
app.add_middleware(
    SessionMiddleware, secret_key=os.getenv("SESSION_SECRET") or secrets.token_hex(32),
    session_cookie="fast_session", max_age=604800, same_site="lax",
    https_only=os.getenv("COOKIE_SECURE") == "1",
)


@app.middleware("http")
async def protect(request: Request, call_next):
    if request.method not in ("GET", "HEAD") and request.headers.get("sec-fetch-site") == "cross-site":
        return JSONResponse({"detail": "Запрос отклонён"}, 403)
    response = await call_next(request)
    if not request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(psycopg.Error)
async def unavailable(request: Request, error):
    message = "База данных недоступна. Попробуй позже."
    if request.url.path in ("/register", "/login", "/account"):
        return templates.TemplateResponse(request, request.url.path[1:] + ".html",
                                          {"error": message, "user": request.session.get("user")},
                                          status_code=503)
    return JSONResponse({"detail": message}, 503)


@app.get("/")
def index(request: Request):
    return templates.TemplateResponse(request, "index.html", {"user": request.session.get("user")})


@app.get("/register")
@app.get("/login")
def form_page(request: Request):
    if request.session.get("user"):
        return RedirectResponse("/account", 303)
    return templates.TemplateResponse(request, request.url.path[1:] + ".html", {})


def signed_in(request, user):
    request.session.clear()
    request.session["user"] = {"id": user["id"], "name": user["name"] or user["email"]}
    return RedirectResponse("/", 303)


@app.post("/register")
def register(request: Request, name: str = Form(""), email: str = Form(""),
             password: str = Form(""), password_confirm: str = Form("")):
    values, error = auth.validate_registration(name, email, password, password_confirm)
    if values:
        auth.ensure_auth_schema()
        row = auth.register_user(*values, password)
        if row:
            return signed_in(request, dict(zip(("id", "name", "email"), row)))
        error = "Эта почта уже зарегистрирована. Войди в аккаунт."
    return templates.TemplateResponse(request, "register.html",
        {"name": name, "email": email, "error": error}, status_code=400)


@app.post("/login")
def login(request: Request, email: str = Form(""), password: str = Form("")):
    if email and password and "\x00" not in email:
        auth.ensure_auth_schema()
        user = auth.authenticate_user(email, password)
        if user:
            return signed_in(request, user)
    return templates.TemplateResponse(request, "login.html",
        {"email": email, "error": "Неверная почта или пароль."}, status_code=401)


@app.post("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/", 303)


@app.get("/account")
def account(request: Request):
    user = request.session.get("user")
    if not user:
        return RedirectResponse("/login", 303)
    return templates.TemplateResponse(request, "account.html",
        {"user": user, "recent": storage.recent(user["id"])})


def owner(request):
    if not request.session.get("user"):
        raise HTTPException(401, "Войди в аккаунт.")
    uid = request.session["user"]["id"]
    if request.headers.get("x-account", str(uid)) != str(uid):
        raise HTTPException(403, "Аккаунт изменился. Обнови страницу.")
    return uid


class Note(BaseModel):
    title: str
    content: str
    length: Literal["short", "medium", "detailed"]
    structure: Literal["blocks", "theses"]
    id: int | None = None


@app.get("/api/summaries")
def library(request: Request):
    return storage.list_all(owner(request))


@app.post("/api/summaries")
def save_note(request: Request, note: Note):
    uid = owner(request)
    if not note.content.strip() or "\x00" in note.content + note.title:
        raise HTTPException(400, "Проверь текст конспекта.")
    return storage.save(uid, note)


@app.delete("/api/summaries/{note_id}")
def delete_note(request: Request, note_id: int):
    storage.delete(owner(request), note_id)
    return {"ok": True}


@app.post("/upload", response_class=HTMLResponse)
async def upload(request: Request, file: UploadFile = File(...)):
    """Путь одного запроса: файл -> текст -> модель -> сохранение -> страница."""
    data = await file.read()
    text = extract_or_error(file.filename, data)       # слой обработки
    headings = headings_or_empty(file.filename, data)
    summary = summarize_or_error(text, headings=headings)  # слой модели
    return templates.TemplateResponse(request, "index.html", {"user": request.session.get("user"), "initial": summary})
 
 
@app.post("/upload-text", response_class=HTMLResponse)
def upload_text(request: Request, text: str = Form(...)):
    """Текст из формы на странице -> модель -> сохранение -> страница."""
    summary = summarize_or_error(text)
    return templates.TemplateResponse(request, "index.html", {"user": request.session.get("user"), "initial": summary})
 
 
@app.get("/api/model-check")
def model_check():
    answer = llm.ask_model("Ответь одним словом: ты работаешь?")
    return {"model_answer": answer}
 
 
@app.post("/api/summarize")
async def api_summarize(file: UploadFile = File(...), length: str = Form("short"), structure: str = Form("theses")):
    """Тот же путь, но ответ в JSON. Это и есть договорённость между фронтом и бэком."""
    data = file.file.read()
    text = extract_or_error(file.filename, data)
    headings = headings_or_empty(file.filename, data)
    started = time.perf_counter()
    summary = summarize_or_error(text, length, structure, headings)
    seconds = round(time.perf_counter() - started, 1)
    return {
        "title": file.filename,
        "summary": summary,
        "seconds": seconds,  # время работы модели, для проверки «меньше 60 секунд»
        "headings": headings,
        # Для проверки НФТ-01: заголовки документа, которых нет в конспекте.
        "missing_headings": llm.missing_headings(summary, headings) if structure == "blocks" else [],
    }
 
@app.post("/api/summarize-text")
def api_summarize_text(body: TextIn):
    """Текст из JSON -> модель -> сохранение -> JSON."""
    started = time.perf_counter()
    summary = summarize_or_error(body.text, body.length, body.structure)
    seconds = round(time.perf_counter() - started, 1)
    return {"title": "Вставленный текст", "summary": summary, "seconds": seconds}
 
 
@app.post("/api/headings")
async def api_headings(file: UploadFile = File(...)):
    """Заголовки документа: для проверки по эталонному списку."""
    data = await file.read()
    try:
        headings = extract.extract_headings(file.filename, data)
    except extract.ExtractError as error:
        raise HTTPException(status_code=400, detail=str(error))
    return {"filename": file.filename, "headings": headings}