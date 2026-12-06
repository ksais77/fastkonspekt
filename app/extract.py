# Слой обработки: достаём текст из файла.
#
# Поддерживаются PDF (PyMuPDF), DOCX (python-docx) и TXT.
# Если файл нельзя обработать, поднимается ExtractError с понятным
# сообщением: его можно показывать пользователю как есть.
 
import io
import os
import re
 
import pymupdf
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
 
MAX_PDF_PAGES = 20  # граница MVP: документ до 20 страниц
 
 
class ExtractError(Exception):
    """Файл не удалось обработать. Текст ошибки адресован пользователю."""
 
 
def extract_text(filename: str, data: bytes) -> str:
    """Возвращает чистый текст файла. Формат определяется по расширению."""
    extension = os.path.splitext(filename or "")[1].lower()
 
    if extension == ".pdf":
        text = _extract_pdf(data)
    elif extension == ".docx":
        text = _extract_docx(data)
    elif extension == ".txt":
        text = _extract_txt(data)
    else:
        raise ExtractError(
            "Неподдерживаемый формат файла. Загрузите PDF, DOCX или TXT."
        )
 
    text = _clean(text)
    if not text:
        if extension == ".pdf":
            raise ExtractError(
                "В PDF нет текста. Если это скан или картинка, "
                "такие документы пока не поддерживаются."
            )
        raise ExtractError("Файл пустой: в нём нет текста.")
    return text
 
 
def _extract_pdf(data: bytes) -> str:
    try:
        document = pymupdf.open(stream=data, filetype="pdf")
    except Exception:
        raise ExtractError("Не удалось открыть PDF: файл повреждён.")
 
    with document:
        if document.needs_pass:
            raise ExtractError("PDF защищён паролем, такой файл не поддерживается.")
        if document.page_count > MAX_PDF_PAGES:
            raise ExtractError(
                f"В документе {document.page_count} стр., "
                f"допустимо не больше {MAX_PDF_PAGES}."
            )
        # sort=True: блоки текста идут в порядке чтения, а не в порядке записи в файле
        pages = [page.get_text("text", sort=True) for page in document]
    return "\n\n".join(pages)
 
 
def _extract_docx(data: bytes) -> str:
    try:
        document = Document(io.BytesIO(data))
    except Exception:
        raise ExtractError("Не удалось открыть DOCX: файл повреждён.")
 
    # Абзацы и таблицы берём в том порядке, в котором они стоят в документе.
    parts = []
    for item in document.iter_inner_content():
        if isinstance(item, Paragraph):
            parts.append(item.text)
        elif isinstance(item, Table):
            for row in item.rows:
                cells = []
                for cell in row.cells:
                    # объединённые ячейки python-docx отдаёт повторно, пропускаем повторы
                    if cell.text and cell.text not in cells:
                        cells.append(cell.text)
                if cells:
                    parts.append(" | ".join(cells))
    return "\n".join(parts)
 
 
def _extract_txt(data: bytes) -> str:
    # Файлы из Блокнота Windows бывают в cp1251, поэтому пробуем несколько кодировок.
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1251", errors="replace")
 
 
def _clean(text: str) -> str:
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)   # пробелы в конце строк
    text = re.sub(r"\n{3,}", "\n\n", text)   # не больше одной пустой строки подряд
    return text.strip()
 