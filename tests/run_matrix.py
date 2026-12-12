"""Проверка модуля генерации (пакет 3.4): прогоняет документ через все 6 сочетаний.

Запуск (сервер должен работать, USE_OLLAMA=1):
    python tests/run_matrix.py путь/к/документу.pdf [http://localhost:8000]
"""
import sys
from pathlib import Path

import httpx

LENGTHS = ["short", "medium", "detailed"]
STRUCTURES = ["theses", "blocks"]
LIMIT_SECONDS = 60


def structure_ok(summary: str, structure: str) -> bool:
    lines = [l.strip() for l in summary.splitlines()]
    if structure == "theses":
        return sum(l.startswith(("- ", "* ")) for l in lines) >= 2
    return any(l.startswith("## ") for l in lines)


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    path = Path(sys.argv[1])
    base = sys.argv[2] if len(sys.argv) > 2 else "http://localhost:8000"
    data = path.read_bytes()

    failed = False
    print(f"Документ: {path.name}\n")
    print(f"{'объём':9} {'структура':8} {'слов':>5} {'сек':>6}  {'<60с':5} {'формат':7} пропущено заголовков")
    for structure in STRUCTURES:
        words = {}
        for length in LENGTHS:
            try:
                r = httpx.post(
                    f"{base}/api/summarize",
                    params={"length": length, "structure": structure},
                    files={"file": (path.name, data)},
                    timeout=300,
                )
            except httpx.HTTPError as e:
                print(f"{length:9} {structure:8} ОШИБКА СВЯЗИ: {e!r}")
                failed = True
                continue
            if r.status_code != 200:
                print(f"{length:9} {structure:8} ОШИБКА {r.status_code}: {r.text}")
                failed = True
                continue
            j = r.json()
            n = len(j["summary"].split())
            words[length] = n
            fast = j["seconds"] < LIMIT_SECONDS
            fmt = structure_ok(j["summary"], structure)
            miss = j["missing_headings"]
            failed |= not (fast and fmt)
            print(f"{length:9} {structure:8} {n:5} {j['seconds']:6.1f}  "
                  f"{'да' if fast else 'НЕТ':5} {'да' if fmt else 'НЕТ':7} {len(miss)}"
                  + (f" {miss}" if miss else ""))
        if len(words) == 3 and not (words["short"] < words["medium"] < words["detailed"]):
            print(f"  ! для «{structure}» объёмы не растут: {words}")
            failed = True
    print("\nИТОГ:", "есть замечания" if failed else "всё в порядке")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
