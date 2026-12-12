#!/usr/bin/env python3
"""Build report.md from a labeled run: error rates per model, pattern and month.

Input (run directory): hits.jsonl, denominators.json, labels_*.jsonl
Optional --prev: an earlier run directory to compare pattern rates against.

Rate = labeled agent errors per 100 user turns. It measures how often the user
had to correct the agent, not how often the agent was wrong.
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import math
from pathlib import Path

PATTERNS = {
    "F01": "Готово без проверки у пользователя",
    "F02": "Тот же баг после фикса",
    "F03": "Сделал не то, что просили",
    "F04": "Вышел за скоуп",
    "F05": "Сломал работающее",
    "F06": "Выдумал или проигнорировал контекст",
    "F07": "Ошибся в окружении",
    "F08": "Лишний процесс и вопросы",
    "F09": "Многословие и не тот формат",
    "F10": "Другое",
}
MIN_TURNS = 200  # below this a per-model rate is noise


def load_run(run: Path) -> tuple[dict, list[dict], dict[int, dict]]:
    denominators = json.loads((run / "denominators.json").read_text())
    hits = [json.loads(line) for line in open(run / "hits.jsonl")]
    labels: dict[int, dict] = {}
    for path in glob.glob(str(run / "labels_*.jsonl")):
        for line in open(path):
            line = line.strip()
            if line:
                rec = json.loads(line)
                labels[int(rec["id"])] = rec
    return denominators, hits, labels


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% interval for a proportion; honest about small samples."""
    if n == 0:
        return 0.0, 0.0
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), centre + half


def errors(hits: list[dict], labels: dict[int, dict]) -> list[dict]:
    out = []
    for hit in hits:
        label = labels.get(hit["id"], {}).get("label", "?")
        if label.startswith("F"):
            out.append({**hit, "label": label, "note": labels[hit["id"]].get("note", "")})
    return out


def pattern_rates(denominators: dict, errs: list[dict]) -> dict[str, float]:
    turns = sum(denominators.values()) or 1
    counts = collections.Counter(e["label"] for e in errs)
    return {p: counts[p] / turns * 100 for p in PATTERNS}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--prev", type=Path)
    args = parser.parse_args()

    denominators, hits, labels = load_run(args.run)
    errs = errors(hits, labels)
    unlabeled = sum(1 for h in hits if h["id"] not in labels)

    turns_by_model: collections.Counter[str] = collections.Counter()
    turns_by_month: collections.Counter[str] = collections.Counter()
    for key, n in denominators.items():
        src, model, month = key.split("|")
        turns_by_model[f"{src}:{model}"] += n
        turns_by_month[month] += n
    errs_by_model = collections.Counter(f"{e['src']}:{e['model']}" for e in errs)
    errs_by_month = collections.Counter(e["month"] for e in errs)
    total_turns = sum(turns_by_model.values())

    lines = ["# Аудит ошибок агентов", ""]
    lines.append(
        f"Реплик пользователя: {total_turns}. Кандидатов: {len(hits)}. "
        f"Ошибок агента после разметки: {len(errs)} "
        f"({len(errs) / max(total_turns, 1) * 100:.2f} на 100 реплик)."
    )
    if unlabeled:
        lines.append(f"Не размечено кандидатов: {unlabeled}. Цифры занижены.")
    lines += ["", "## По паттернам", "", "| Паттерн | Случаев | На 100 реплик | Было | Δ |", "|---|---|---|---|---|"]
    now = pattern_rates(denominators, errs)
    before = {}
    if args.prev:
        p_den, p_hits, p_labels = load_run(args.prev)
        before = pattern_rates(p_den, errors(p_hits, p_labels))
    counts = collections.Counter(e["label"] for e in errs)
    for code, name in sorted(PATTERNS.items(), key=lambda kv: -counts[kv[0]]):
        prev_rate = f"{before[code]:.2f}" if before else "—"
        delta = f"{now[code] - before[code]:+.2f}" if before else "—"
        lines.append(f"| {code} {name} | {counts[code]} | {now[code]:.2f} | {prev_rate} | {delta} |")

    lines += ["", "## По моделям", "", f"Модели меньше чем с {MIN_TURNS} репликами не сравниваются.", "",
              "| Модель | Реплик | Ошибок | На 100 реплик | 95% интервал | Топ-паттерн |", "|---|---|---|---|---|---|"]
    for model, n in turns_by_model.most_common():
        if n < MIN_TURNS:
            continue
        k = errs_by_model[model]
        lo, hi = wilson(k, n)
        top = collections.Counter(e["label"] for e in errs if f"{e['src']}:{e['model']}" == model).most_common(1)
        top_s = f"{top[0][0]} ({top[0][1]})" if top else "—"
        lines.append(f"| {model} | {n} | {k} | {k / n * 100:.2f} | {lo * 100:.1f}–{hi * 100:.1f} | {top_s} |")

    lines += ["", "## По месяцам", "", "| Месяц | Реплик | Ошибок | На 100 реплик |", "|---|---|---|---|"]
    for month in sorted(turns_by_month):
        n, k = turns_by_month[month], errs_by_month[month]
        lines.append(f"| {month} | {n} | {k} | {k / max(n, 1) * 100:.2f} |")

    lines += ["", "## Примеры", ""]
    for code in PATTERNS:
        examples = [e for e in errs if e["label"] == code][:3]
        for e in examples:
            lines.append(f"- **{code}** {e['month']} {e['src']}:{e['model']}: {e['note']}")

    (args.run / "report.md").write_text("\n".join(lines) + "\n")
    print(f"wrote {args.run / 'report.md'}")


if __name__ == "__main__":
    main()
