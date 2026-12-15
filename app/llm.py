# Слой модели: отправляем текст в локальную модель и получаем ответ.
 
import os
import re
 
import httpx
 
# Переключатель: 0 — заглушка, 1 — настоящая модель через Ollama.
USE_OLLAMA = os.getenv("USE_OLLAMA", "0") == "1"
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
MODEL = os.getenv("OLLAMA_MODEL", "gemma3:4b")
TIMEOUT = 300 # секунд, запас на длинные документы
# Окно контекста: 32768 токенов хватает на 20 страниц и помещается в видеопамять (проверено на gemma3:4b).
NUM_CTX = int(os.getenv("OLLAMA_NUM_CTX", "32768"))
from app.limits import MAX_TEXT_CHARS as MAX_INPUT_CHARS  # общий лимит, см. limits.py
 
SYSTEM_PROMPT = (
    "Ты составляешь конспекты документов на русском языке. "
    "Пиши только по тексту документа, ничего не придумывай. "
    "Оформляй ответ в Markdown. Выдавай только конспект, без вступлений."
)
 
LENGTHS = {
    "short": "Сделай краткий конспект: только главное.",
    "medium": "Сделай конспект среднего объёма: главное и важные детали.",
    "detailed": "Сделай подробный конспект: сохрани все существенные детали.",
}
 
STRUCTURES = {
    "theses": "Оформи списком тезисов, каждый пункт начинай с '- '.",
    "blocks": "Раздели на блоки с подзаголовками, начинающимися с '## '.",
}
 
class InputError(ValueError):
    """Неправильные входные данные (текст, объём, структура): ошибка пользователя, а не сервиса."""
 
 
# Объём конспекта: (доля от числа слов документа, минимум слов, максимум слов).
LENGTH_TARGETS = {
    "short": (0.05, 60, 150),
    "medium": (0.12, 120, 300),
    "detailed": (0.25, 200, 400),
}
 
 
def target_words(text: str, length: str) -> int:
    """Сколько слов должно быть в конспекте: доля от документа в заданных границах."""
    share, low, high = LENGTH_TARGETS[length]
    return max(low, min(high, round(len(text.split()) * share)))
 
 
def ask_model(prompt: str, system: str | None = None, max_tokens: int | None = None) -> str:
    """Единственный вызов Ollama: отправляет запрос, возвращает текст ответа."""
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
 
    options = {"num_ctx": NUM_CTX}
    if max_tokens:
        options["num_predict"] = max_tokens  # ограничение длины ответа, чтобы не ждать дольше нужного
 
    response = httpx.post(
        f"{OLLAMA_URL}/api/chat",
        json={
            "model": MODEL,
            "stream": False,
            "messages": messages,
            "options": options,
        },
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    return response.json()["message"]["content"]
 
 
MAX_PROMPT_HEADINGS = 50  # чтобы список заголовков не раздувал запрос
 
 
def headings_prompt(headings: list[dict]) -> str:
    """Просьба сохранить заголовки документа как подзаголовки конспекта."""
    lines = [
        f"{'#' * min(h['level'] + 1, 4)} {h['text']}"
        for h in headings[:MAX_PROMPT_HEADINGS]
    ]
    return (
        "У документа есть заголовки. Используй КАЖДЫЙ из них как подзаголовок "
        "конспекта, ровно в таком виде и в таком порядке, ничего не пропускай "
        "и не переименовывай, даже если по разделу мало текста:\n" + "\n".join(lines)
    )
 
 
def _plain(text: str) -> str:
    """Для сравнения: без номера в начале, без знаков, в нижнем регистре."""
    text = re.sub(r"^\d+(?:\.\d+)*[.)]?\s*", "", text.strip())
    return re.sub(r"[^\w]+", " ", text.lower()).strip()
 
 
def missing_headings(summary: str, headings: list[dict]) -> list[str]:
    """Заголовки документа, которых нет в конспекте."""
    plain_summary = _plain(summary)
    return [h["text"] for h in headings if _plain(h["text"]) not in plain_summary]
 
 
def _clean_output(summary: str) -> str:
    """Убирает обёртку ``` , в которую модель иногда заворачивает ответ."""
    summary = summary.strip()
    m = re.fullmatch(r"```[a-zA-Z]*\n(.*?)\n?```", summary, flags=re.S)
    return (m.group(1) if m else summary).strip()
 
 
def summarize(
    text: str,
    length: str = "short",
    structure: str = "theses",
    headings: list[dict] | None = None,
) -> str:
    if not text or not text.strip():
        raise InputError("Нет текста для конспекта.")
    if length not in LENGTHS:
        raise InputError(f"Неизвестный объём: {length}. Допустимо: {', '.join(LENGTHS)}.")
    if structure not in STRUCTURES:
        raise InputError(f"Неизвестная структура: {structure}. Допустимо: {', '.join(STRUCTURES)}.")
    if len(text) > MAX_INPUT_CHARS:
        raise InputError("Текст слишком большой: сократите документ до 20 страниц.")
 
    if not USE_OLLAMA:
        return f"Заглушка: модель не подключена. Объём: {length}, структура: {structure}."
 
    words = target_words(text, length)
    system = " ".join([
        SYSTEM_PROMPT,
        LENGTHS[length],
        f"Объём конспекта: примерно {words} слов.",
        STRUCTURES[structure],
    ])
    # Заголовки сохраняем только в режиме «по блокам»: в списке тезисов им нет места.
    if structure == "blocks" and headings:
        system += "\n\n" + headings_prompt(headings)
    # ~3 токена на русское слово + запас; верхняя граница по времени.
    answer = ask_model(text, system=system, max_tokens=words * 3 + 100)
    return _clean_output(answer)