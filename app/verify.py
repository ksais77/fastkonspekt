# Сверка конспекта с оригиналом: ищем то, чего в документе нет (выдумки модели)
# и то, что важное пропущено. Работает без модели, по тексту.
#
# Это автоматический фильтр, а не замена чтению: он показывает, ГДЕ смотреть глазами.

import re
from collections import Counter

STEM = 5            # слово сравниваем по первым 5 буквам, чтобы «вода»/«воды»/«водой» совпадали
MIN_WORD = 4        # короткие слова (союзы, предлоги) не учитываем
GROUNDED_SHARE = 0.6  # доля слов предложения, найденных в оригинале; меньше — подозрение на выдумку
TOP_TERMS = 15      # сколько самых частых терминов оригинала должно быть в конспекте

_WORD = re.compile(r"[а-яёa-z]+", re.IGNORECASE)
_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
_STOP = {
    "этот", "этого", "этой", "этом", "также", "которые", "который", "которая", "которое",
    "быть", "было", "были", "есть", "если", "чтобы", "когда", "после", "перед", "между",
    "более", "менее", "очень", "может", "могут", "можно", "нужно", "через", "только",
}


def _stems(text: str) -> list[str]:
    return [
        w.lower()[:STEM]
        for w in _WORD.findall(text)
        if len(w) >= MIN_WORD and w.lower() not in _STOP
    ]


def _numbers(text: str) -> set[str]:
    return {n.replace(",", ".") for n in _NUMBER.findall(text)}


def _sentences(summary: str) -> list[str]:
    """Предложения и пункты конспекта; подзаголовки (#) не считаем: они берутся из документа."""
    parts = []
    for line in summary.splitlines():
        line = re.sub(r"^\s*(?:[-*]|\d+[.)])\s+", "", line.strip())
        if not line or line.startswith("#"):
            continue
        parts += [p.strip() for p in re.split(r"(?<=[.!?])\s+", line) if p.strip()]
    return parts


def check_summary(original: str, summary: str) -> dict:
    """Сравнивает конспект с оригиналом.

    unsupported_numbers  числа из конспекта, которых нет в оригинале (почти всегда выдумка)
    unsupported_sentences  предложения, большая часть слов которых не встречается в оригинале
    grounding            средняя доля «подтверждённых» слов по конспекту, 0..1
    coverage             какая доля главных терминов оригинала упомянута в конспекте, 0..1
    missing_terms        главные термины оригинала, которых нет в конспекте
    ratio                длина конспекта в % от длины оригинала (в словах)
    """
    original_stems = set(_stems(original))
    original_numbers = _numbers(original)

    unsupported_numbers = sorted(_numbers(summary) - original_numbers)

    unsupported, shares = [], []
    for sentence in _sentences(summary):
        stems = _stems(sentence)
        if len(stems) < 3:
            continue
        share = sum(s in original_stems for s in stems) / len(stems)
        shares.append(share)
        if share < GROUNDED_SHARE:
            unsupported.append({"sentence": sentence, "share": round(share, 2)})

    top = [t for t, _ in Counter(_stems(original)).most_common(TOP_TERMS)]
    summary_stems = set(_stems(summary))
    missing = [t for t in top if t not in summary_stems]

    original_words = max(len(original.split()), 1)
    return {
        "unsupported_numbers": unsupported_numbers,
        "unsupported_sentences": unsupported,
        "grounding": round(sum(shares) / len(shares), 2) if shares else 1.0,
        "coverage": round(1 - len(missing) / len(top), 2) if top else 1.0,
        "missing_terms": missing,
        "ratio": round(100 * len(summary.split()) / original_words, 1),
    }


def verdict(check: dict) -> str:
    """Короткий вывод для таблицы отчёта."""
    if check["unsupported_numbers"] or len(check["unsupported_sentences"]) > 1:
        return "ПРОВЕРИТЬ ГЛАЗАМИ"
    if check["coverage"] < 0.5:
        return "мало охвата"
    return "ок"
