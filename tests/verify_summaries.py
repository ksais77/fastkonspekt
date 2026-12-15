"""Сверка конспектов с оригиналами (пакет «Сверить конспекты с оригиналами»).

Прогоняет документы через все 6 сочетаний, автоматически сверяет каждый конспект
с оригиналом и пишет отчёт report.md. Сервер должен работать с USE_OLLAMA=1.

    python tests/verify_summaries.py doc1.pdf doc2.docx doc3.txt
    python tests/verify_summaries.py doc1.pdf --url http://localhost:8000 --out report.md

Автоматика находит подозрительные места (выдуманные числа, предложения без опоры
в тексте, пропущенные термины). Решение «конспект верный» принимает человек:
в отчёте для каждого конспекта есть строка для отметки после чтения.
"""
import argparse
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import extract, verify  # noqa: E402

LENGTHS = ["short", "medium", "detailed"]
STRUCTURES = ["theses", "blocks"]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("files", nargs="+")
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--out", default="report.md")
    args = parser.parse_args()

    rows, details, errors = [], [], 0
    for name in args.files:
        path = Path(name)
        data = path.read_bytes()
        original = extract.extract_text(path.name, data)  # тот же текст, что видит модель
        for structure in STRUCTURES:
            for length in LENGTHS:
                try:
                    r = httpx.post(
                        f"{args.url}/api/summarize",
                        params={"length": length, "structure": structure},
                        files={"file": (path.name, data)},
                        timeout=300,
                    )
                except httpx.HTTPError as e:
                    print(f"{path.name} {length}/{structure}: нет связи с сервером ({e!r})")
                    return 2
                if r.status_code != 200:
                    errors += 1
                    rows.append(f"| {path.name} | {length} | {structure} | ошибка {r.status_code} | | | | |")
                    continue
                j = r.json()
                c = verify.check_summary(original, j["summary"])
                v = verify.verdict(c)
                print(f"{path.name:30} {length:9} {structure:7} {v}")
                rows.append(
                    f"| {path.name} | {length} | {structure} | {v} | {c['grounding']} | {c['coverage']} "
                    f"| {len(c['unsupported_numbers'])} / {len(c['unsupported_sentences'])} | [ ] |"
                )
                if v != "ок":
                    block = [f"### {path.name} — {length} / {structure}: {v}", ""]
                    if c["unsupported_numbers"]:
                        block.append(f"Чисел нет в оригинале: {', '.join(c['unsupported_numbers'])}")
                    for item in c["unsupported_sentences"]:
                        block.append(f"- нет опоры в тексте ({item['share']}): {item['sentence']}")
                    if c["coverage"] < 0.5:
                        block.append("Не упомянуты главные термины: " + ", ".join(t + "…" for t in c["missing_terms"]))
                    details += block + [""]

    report = [
        "# Сверка конспектов с оригиналами", "",
        "| Документ | Объём | Структура | Автопроверка | Опора в тексте (0–1) | Охват терминов (0–1) "
        "| Чисел / предложений без опоры | Прочитано человеком |",
        "|---|---|---|---|---|---|---|---|",
        *rows, "",
        "«Опора в тексте» — доля слов конспекта, которые есть в оригинале. «Охват» — доля главных "
        "терминов оригинала, упомянутых в конспекте. «ПРОВЕРИТЬ ГЛАЗАМИ» — есть число, которого нет "
        "в оригинале, или несколько предложений без опоры.", "",
        "## Что смотреть глазами", "", *(details or ["Подозрительных мест не найдено."]),
    ]
    Path(args.out).write_text("\n".join(report), encoding="utf-8")
    print(f"\nОтчёт: {args.out}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
