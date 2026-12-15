# Слой API: принимает запросы и отдаёт ответы.
# Здесь только склейка слоёв, своей логики в этом файле нет.
 
import time
 
import httpx
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
 
from app import extract, llm, storage
 
app = FastAPI(title="Свод — скелет")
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
 
 
@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    """Главная страница: форма загрузки и список обработанных документов."""
    return templates.TemplateResponse(
        request, "index.html", {"documents": storage.list_all(), "last": None}
    )
 
@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse(
        request, "login.html", {}
    )
 
 
@app.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    return templates.TemplateResponse(
        request, "register.html", {}
    )
 
 
@app.post("/upload", response_class=HTMLResponse)
async def upload(request: Request, file: UploadFile = File(...)):
    """Путь одного запроса: файл -> текст -> модель -> сохранение -> страница."""
    data = await file.read()
    text = extract_or_error(file.filename, data)       # слой обработки
    headings = headings_or_empty(file.filename, data)
    summary = summarize_or_error(text, headings=headings)  # слой модели
    doc = storage.save(file.filename, summary)         # слой хранения
    return templates.TemplateResponse(
        request, "index.html", {"documents": storage.list_all(), "last": doc}
    )
 
 
@app.post("/upload-text", response_class=HTMLResponse)
def upload_text(request: Request, text: str = Form(...)):
    """Текст из формы на странице -> модель -> сохранение -> страница."""
    summary = summarize_or_error(text)
    doc = storage.save("Текст из формы", summary)
    return templates.TemplateResponse(
        request, "index.html", {"documents": storage.list_all(), "last": doc}
    )
 
 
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
    storage.save(file.filename, summary)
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
    storage.save("Текст из запроса", summary)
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