# Слой обработки: достаём текст и заголовки из файла.
#
# Поддерживаются PDF (PyMuPDF), DOCX (python-docx) и TXT.
# Если файл нельзя обработать, поднимается ExtractError с понятным
# сообщением: его можно показывать пользователю как есть.

import io
import os
import re
import zipfile
from collections import Counter

import pymupdf
from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.limits import (
    MAX_FILE_BYTES,
    MAX_PDF_PAGES,
    MAX_TEXT_CHARS,
    MAX_UNPACKED_BYTES,
    MIN_TEXT_WORDS,
)

MAX_HEADING_LEVEL = 6


class ExtractError(Exception):
    """Файл не удалось обработать. Текст ошибки адресован пользователю."""


# ---------------------------------------------------------------- текст


def extract_text(filename: str, data: bytes) -> str:
    """Возвращает чистый текст файла. Формат определяется по расширению."""
    extension = _extension(filename)
    check_file(extension, data)  # сначала файл целиком, потом уже разбираем

    if extension == ".pdf":
        text = _extract_pdf(data)
    elif extension == ".docx":
        text = _extract_docx(data)
    else:
        text = _decode_txt(data)

    text = _clean(text)
    if not text:
        if extension == ".pdf":
            raise ExtractError(
                "В PDF нет текста. Если это скан или картинка, "
                "такие документы пока не поддерживаются."
            )
        raise ExtractError("Файл пустой: в нём нет текста.")
    check_text(text)
    return text


# ------------------------------------------------- проверка файла и текста


def check_file(extension: str, data: bytes) -> None:
    """Проверяет сам файл: размер и то, что содержимое совпадает с расширением.

    Расширение легко поменять вручную (photo.exe -> photo.pdf), поэтому
    смотрим на первые байты файла, а не только на имя.
    """
    if not data:
        raise ExtractError("Файл пустой: в нём нет текста.")
    if len(data) > MAX_FILE_BYTES:
        raise ExtractError(
            f"Файл слишком большой ({len(data) / 1024 / 1024:.1f} МБ), "
            f"допустимо не больше {MAX_FILE_BYTES // 1024 // 1024} МБ."
        )

    if extension == ".pdf":
        if b"%PDF-" not in data[:1024]:
            raise ExtractError("Файл не похож на PDF: содержимое не совпадает с расширением.")
    elif extension == ".docx":
        _check_docx_container(data)
    else:
        _check_txt_is_text(data)


def check_upload(filename: str, data: bytes) -> None:
    """То же, что check_file, но по имени файла: расширение определяется само."""
    check_file(_extension(filename), data)


def _check_docx_container(data: bytes) -> None:
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        raise ExtractError(
            "Это старый формат Word (.doc). Откройте файл в Word и сохраните как .docx."
        )
    if not zipfile.is_zipfile(io.BytesIO(data)):
        raise ExtractError("Файл не похож на DOCX: содержимое не совпадает с расширением.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = archive.namelist()
            unpacked = sum(info.file_size for info in archive.infolist())
    except zipfile.BadZipFile:
        raise ExtractError("Не удалось открыть DOCX: файл повреждён.")
    if "word/document.xml" not in names:
        raise ExtractError("Файл не похож на DOCX: внутри нет документа Word.")
    if unpacked > MAX_UNPACKED_BYTES:
        raise ExtractError("DOCX слишком большой после распаковки: файл не будет обработан.")


def _check_txt_is_text(data: bytes) -> None:
    """Отсеиваем бинарные файлы, переименованные в .txt."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):  # UTF-16: нули в байтах — это нормально
        return
    sample = data[:4096]
    if sample.startswith((b"%PDF-", b"PK\x03\x04", b"MZ", b"\x89PNG", b"\xff\xd8\xff")):
        raise ExtractError("Файл не похож на текстовый: содержимое не совпадает с расширением.")
    bad = sum(1 for b in sample if b < 9 or 13 < b < 32)
    if b"\x00" in sample or bad / max(len(sample), 1) > 0.05:
        raise ExtractError("Файл не похож на текстовый: содержимое не совпадает с расширением.")


def check_text(text: str) -> None:
    """Проверяет уже извлечённый (или вставленный) текст: хватает ли, не слишком ли много, читается ли."""
    words = len(text.split())
    if words < MIN_TEXT_WORDS:
        raise ExtractError(
            f"В тексте слишком мало слов ({words}): для конспекта нужно хотя бы {MIN_TEXT_WORDS}."
        )
    if len(text) > MAX_TEXT_CHARS:
        raise ExtractError(
            f"Текст слишком большой ({len(text)} зн.), допустимо не больше {MAX_TEXT_CHARS} "
            f"(около {MAX_PDF_PAGES} страниц). Сократите документ."
        )
    visible = [c for c in text if not c.isspace()]
    broken = text.count("\ufffd") + text.count("(cid:")
    letters = sum(c.isalpha() for c in visible)
    if broken / max(len(visible), 1) > 0.05 or letters / max(len(visible), 1) < 0.4:
        raise ExtractError(
            "Текст не читается: похоже на сломанную кодировку или не текстовый документ. "
            "Попробуйте сохранить файл заново."
        )


def prepare_text(text: str) -> str:
    """Для текста из формы: та же очистка и проверки, что и для текста из файла."""
    text = _clean(text or "")
    if not text:
        raise ExtractError("Текст пустой: вставьте текст документа.")
    check_text(text)
    return text


def _extension(filename: str) -> str:
    extension = os.path.splitext(filename or "")[1].lower()
    if extension not in (".pdf", ".docx", ".txt"):
        raise ExtractError(
            "Неподдерживаемый формат файла. Загрузите PDF, DOCX или TXT."
        )
    return extension


def _open_pdf(data: bytes):
    try:
        document = pymupdf.open(stream=data, filetype="pdf")
    except Exception:
        raise ExtractError("Не удалось открыть PDF: файл повреждён.")
    if document.needs_pass:
        document.close()
        raise ExtractError("PDF защищён паролем, такой файл не поддерживается.")
    if document.page_count > MAX_PDF_PAGES:
        count = document.page_count
        document.close()
        raise ExtractError(
            f"В документе {count} стр., допустимо не больше {MAX_PDF_PAGES}."
        )
    return document


def _open_docx(data: bytes):
    try:
        return Document(io.BytesIO(data))
    except Exception:
        raise ExtractError("Не удалось открыть DOCX: файл повреждён.")


def _extract_pdf(data: bytes) -> str:
    with _open_pdf(data) as document:
        # sort=True: блоки текста идут в порядке чтения, а не в порядке записи в файле
        pages = [page.get_text("text", sort=True) for page in document]
    return "\n\n".join(pages)


def _extract_docx(data: bytes) -> str:
    document = _open_docx(data)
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


def _decode_txt(data: bytes) -> str:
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


# ------------------------------------------------------------ заголовки


def extract_headings(filename: str, data: bytes) -> list[dict]:
    """Возвращает заголовки документа в порядке следования.

    Каждый заголовок: {"level": 1..6, "text": "..."}. Если заголовков нет,
    возвращается пустой список (это не ошибка).

    DOCX: по стилям «Заголовок N», по уровню структуры; если их нет вообще,
          по размеру шрифта и полужирному начертанию.
    PDF:  по оглавлению (закладкам) файла; если его нет, по размеру шрифта
          и полужирному начертанию.
    TXT:  по разметке (#, нумерация «1.2 Название», строки ПРОПИСНЫМИ).
    """
    extension = _extension(filename)
    if extension == ".pdf":
        return _headings_pdf(data)
    if extension == ".docx":
        return _headings_docx(data)
    return _headings_txt(_clean(_decode_txt(data)))


_HEADING_STYLE = re.compile(r"^(?:heading|заголовок)\s*(\d)$", re.IGNORECASE)
_TITLE_STYLES = ("title", "название")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _looks_like_heading(text: str) -> bool:
    """Общая проверка: короткая строка, не номер страницы, не обычное предложение."""
    if not 2 <= len(text) <= 150:
        return False
    if text.replace(" ", "").isdigit():
        return False
    return not text.endswith((".", ",", ";"))


# --- DOCX


def _headings_docx(data: bytes) -> list[dict]:
    document = _open_docx(data)

    found = []
    for paragraph in document.paragraphs:
        text = _norm(paragraph.text)
        if not text:
            continue
        level = _docx_heading_level(paragraph)
        if level:
            found.append({"level": min(level, MAX_HEADING_LEVEL), "text": text})
    if found:
        return found

    # Стилей заголовков нет (автор выделял вручную): ищем по оформлению.
    blocks = []
    for paragraph in document.paragraphs:
        text = _norm(paragraph.text)
        if text:
            size, bold = _docx_font(paragraph)
            blocks.append((text, size, bold))
    return _headings_by_format(blocks)


def _docx_heading_level(paragraph) -> int | None:
    # Явный уровень структуры у самого абзаца. 9 в Word означает «обычный текст».
    values = paragraph._p.xpath("./w:pPr/w:outlineLvl/@w:val")
    if values:
        return int(values[0]) + 1 if int(values[0]) < 9 else None

    # Иначе смотрим стиль абзаца и стили, на которых он основан.
    style = paragraph.style
    while style is not None:
        name = (style.name or "").strip()
        match = _HEADING_STYLE.match(name)
        if match:
            return int(match.group(1))
        if name.lower() in _TITLE_STYLES:
            return 1
        values = style.element.xpath("./w:pPr/w:outlineLvl/@w:val")
        if values:
            return int(values[0]) + 1 if int(values[0]) < 9 else None
        style = style.base_style
    return None


def _style_attr(style, attr):
    while style is not None:
        value = getattr(style.font, attr)
        if value is not None:
            return value
        style = style.base_style
    return None


def _docx_font(paragraph) -> tuple[float, bool]:
    """Размер шрифта (пт; 0, если не задан) и «весь абзац полужирный»."""
    sizes, bold_chars, total = Counter(), 0, 0
    for run in paragraph.runs:
        length = len(run.text)
        if not length:
            continue
        size = run.font.size or _style_attr(paragraph.style, "size")
        sizes[size.pt if size else 0] += length
        bold = run.bold if run.bold is not None else _style_attr(paragraph.style, "bold")
        bold_chars += length if bold else 0
        total += length
    if not total:
        return 0, False
    return sizes.most_common(1)[0][0], bold_chars / total >= 0.8


# --- PDF


def _headings_pdf(data: bytes) -> list[dict]:
    with _open_pdf(data) as document:
        # Оглавление, зашитое в файл, надёжнее любых догадок.
        toc = [
            {"level": min(level, MAX_HEADING_LEVEL), "text": _norm(title)}
            for level, title, _page in document.get_toc()
            if _norm(title)
        ]
        if toc:
            return toc

        blocks = []  # (текст, размер, полужирный, номер страницы)
        for number, page in enumerate(document):
            for block in page.get_text("dict", sort=True)["blocks"]:
                if block["type"] == 0:
                    blocks.extend((*run, number) for run in _pdf_runs(block))

    # Колонтитулы повторяются на многих страницах: это не заголовки.
    pages_of = {}
    for text, _size, _bold, number in blocks:
        pages_of.setdefault(text, set()).add(number)
    repeated = {text for text, pages in pages_of.items() if len(pages) >= 3}
    return _headings_by_format([b[:3] for b in blocks], ignore=repeated)


def _pdf_runs(block) -> list[tuple[str, float, bool]]:
    """Делит блок на фрагменты с одинаковым оформлением.

    PyMuPDF часто склеивает заголовок и следующий за ним абзац в один блок,
    поэтому оформление оцениваем по строкам, а соседние строки с одинаковым
    оформлением (заголовок в две строки) снова склеиваем.
    """
    runs = []
    for line in block["lines"]:
        parts, sizes, bold_chars, total = [], Counter(), 0, 0
        for span in line["spans"]:
            text = span["text"]
            if not text.strip():
                continue
            parts.append(text)
            sizes[round(span["size"] * 2) / 2] += len(text)
            is_bold = bool(span["flags"] & 16) or "bold" in span["font"].lower()
            bold_chars += len(text) if is_bold else 0
            total += len(text)
        if not total:
            continue
        text = _norm("".join(parts))
        size, bold = sizes.most_common(1)[0][0], bold_chars / total >= 0.8
        if runs and runs[-1][1] == size and runs[-1][2] == bold:
            runs[-1] = (runs[-1][0] + " " + text, size, bold)
        else:
            runs.append((text, size, bold))
    return runs


# --- общий разбор по оформлению (размер шрифта, полужирный)


def _headings_by_format(blocks, ignore=frozenset()) -> list[dict]:
    """blocks: [(текст, размер, полужирный)] в порядке документа.

    ignore: тексты, которые не могут быть заголовками (колонтитулы),
    но учитываются при определении размера основного текста.
    """
    known = Counter()
    for text, size, _bold in blocks:
        if size > 0:
            known[round(size * 2) / 2] += len(text)
    body = known.most_common(1)[0][0] if known else 0  # размер основного текста

    candidates = []  # (текст, размер, крупнее ли основного)
    for text, size, bold in blocks:
        size = round(size * 2) / 2 if size > 0 else body
        if text in ignore or not _looks_like_heading(text):
            continue
        if body and size >= body * 1.12:
            candidates.append((text, size, True))
        elif bold and len(text) <= 100 and size >= body - 0.5:
            candidates.append((text, size, False))

    # Чем крупнее шрифт, тем выше уровень. Полужирный текст обычного размера — самый низкий.
    larger = sorted({size for _t, size, is_larger in candidates if is_larger}, reverse=True)

    # Самый крупный текст, встреченный один раз в самом начале, — название документа.
    # Как и стиль «Название» в Word, оно получает уровень 1 и не сдвигает остальные уровни.
    title_index = None
    if len(larger) >= 2:
        biggest = [i for i, c in enumerate(candidates) if c[2] and c[1] == larger[0]]
        if biggest == [0]:
            title_index = 0
            larger = larger[1:]

    result = []
    for index, (text, size, is_larger) in enumerate(candidates):
        if index == title_index:
            level = 1
        else:
            level = larger.index(size) + 1 if is_larger else len(larger) + 1
        result.append({"level": min(level, MAX_HEADING_LEVEL), "text": text})
    return result


# --- TXT


_MARKDOWN = re.compile(r"^(#{1,6})\s+(\S.*)$")
_NUMBERED = re.compile(r"^(\d+(?:\.\d+)*)[.)]?\s+(\S.*)$")


def _headings_txt(text: str) -> list[dict]:
    result = []
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        match = _MARKDOWN.match(line)
        if match:
            result.append({"level": len(match.group(1)), "text": _norm(match.group(2))})
            continue
        if not _looks_like_heading(line) or len(line) > 80:
            continue
        match = _NUMBERED.match(line)
        if match:
            level = match.group(1).count(".") + 1
            result.append({"level": min(level, MAX_HEADING_LEVEL), "text": line})
        elif line.isupper() and sum(ch.isalpha() for ch in line) >= 3:
            result.append({"level": 1, "text": line})
    return result