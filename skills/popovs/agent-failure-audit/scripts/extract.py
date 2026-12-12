#!/usr/bin/env python3
"""Extract user turns from Claude Code and Codex logs and flag likely corrections.

Writes into --out:
  hits.jsonl          candidate corrections, one JSON per line
  denominators.json   user-turn counts per "src|model|month"

A correction is attributed to the model that wrote the agent message right
before the user's reply. Keyword matching only finds candidates: most hits are
task statements or pasted logs, so they must be labeled before counting.
"""
from __future__ import annotations

import argparse
import collections
import glob
import io
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

HOME = os.path.expanduser("~")

# Phrases a user writes when the agent got something wrong. Russian first,
# English second. Extend for your own language and habits.
CORRECTION_PATTERNS = [
    r"не так", r"не то\b", r"не тот", r"не та\b", r"опять", r"снова",
    r"я же (просил|говорил|сказал)", r"зачем ты", r"почему ты", r"кто тебя прос",
    r"ты (не|сломал|удалил|забыл|соврал|наврал|выдумал|придумал)", r"сломал",
    r"откати", r"верни как было", r"неправильн", r"ошибся", r"ерунд",
    r"не работает", r"не сработал", r"ничего не (изменил|поменял|поменялось|изменилось)",
    r"не просил", r"выдумыва", r"врешь", r"врёшь", r"не проверил", r"проверь сам",
    r"не надо было", r"хватит", r"стоп\b", r"остановись", r"до сих пор",
    r"хуйн", r"бля", r"пиздец", r"нахуя", r"нахер", r"херн", r"фигн",
    r"that's wrong", r"you broke", r"not what i", r"i didn't ask", r"still (broken|not working)",
    r"again\?", r"wtf", r"why did you", r"revert",
]
CORRECTION_RX = re.compile("(" + "|".join(CORRECTION_PATTERNS) + ")", re.IGNORECASE)

# Prompts written by an orchestrator for its subagents are not user feedback.
ORCHESTRATOR_RX = re.compile(
    r"^\s*(ты\s*(—|-)?\s*(worker|reviewer|ревьюер|исполнитель|воркер)|you are|# task|task \d|"
    r"implement the|spec review|ты реализуешь|вернись к task|исправь (code )?review|important issues)",
    re.IGNORECASE,
)
MODEL_RX = re.compile(r'"model"\s*:\s*"((?:gpt|o\d|codex|claude)[^"]*)"')
MAX_USER_CHARS = 3000  # longer messages are pasted documents, not reactions


def text_of(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            part.get("text", "")
            for part in content
            if isinstance(part, dict) and part.get("type") in ("text", "input_text", "output_text")
        )
    return ""


class Collector:
    def __init__(self, since: str) -> None:
        self.since = since
        self.denominators: collections.Counter[tuple[str, str, str]] = collections.Counter()
        self.hits: list[dict] = []

    def user_turn(self, src: str, project: str, model: str, prev: str, text: str, ts: str) -> None:
        text = text.strip()
        if not text or ts[:10] < self.since:
            return
        if text.startswith(("<", "Caveat", "This session is being continued", "# AGENTS", "AGENTS")):
            return
        if "system-reminder" in text or len(text) > MAX_USER_CHARS:
            return
        if ORCHESTRATOR_RX.search(text[:200]):
            return
        month = ts[:7]
        self.denominators[(src, model, month)] += 1
        if CORRECTION_RX.search(text):
            self.hits.append({
                "id": len(self.hits), "src": src, "model": model, "month": month,
                "proj": project, "prev": prev[-450:], "user": text[:1200],
            })


def scan_claude(c: Collector) -> None:
    for path in glob.glob(HOME + "/.claude/projects/*/*.jsonl"):
        project = Path(path).parent.name
        model, prev = "?", ""
        with open(path, errors="ignore") as fh:
            for line in fh:
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if rec.get("isSidechain"):
                    continue
                msg = rec.get("message") or {}
                if rec.get("type") == "assistant":
                    if msg.get("model") and msg["model"] != "<synthetic>":
                        model = msg["model"]
                    text = text_of(msg.get("content"))
                    if text.strip():
                        prev = text
                elif rec.get("type") == "user" and not rec.get("isMeta"):
                    content = msg.get("content")
                    if isinstance(content, list) and any(
                        isinstance(p, dict) and p.get("type") == "tool_result" for p in content
                    ):
                        continue
                    c.user_turn("claude", project, model, prev, text_of(content), rec.get("timestamp", ""))


def codex_lines(path: str):
    if path.endswith(".zst"):
        if not shutil.which("zstd"):
            return io.StringIO("")
        out = subprocess.run(["zstd", "-dc", path], capture_output=True).stdout
        return io.StringIO(out.decode("utf8", "ignore"))
    return open(path, errors="ignore")


def scan_codex(c: Collector) -> None:
    paths = glob.glob(HOME + "/.codex/sessions/**/*.jsonl", recursive=True)
    paths += glob.glob(HOME + "/.codex/archived_sessions/*")
    for path in paths:
        model, prev, cwd = "?", "", ""
        for line in codex_lines(path):
            # Codex stores the model in several record types that changed across versions.
            found = MODEL_RX.search(line[:20000])
            if found:
                model = found.group(1)
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            payload = rec.get("payload") or {}
            if rec.get("type") == "session_meta":
                cwd = payload.get("cwd", "").replace(HOME, "~")
            if rec.get("type") == "response_item" and payload.get("type") == "message":
                text = text_of(payload.get("content"))
                if payload.get("role") == "assistant" and text.strip():
                    prev = text
                elif payload.get("role") == "user":
                    c.user_turn("codex", cwd, model, prev, text, rec.get("timestamp", ""))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="run directory to write into")
    parser.add_argument("--since", default="0000-00-00", help="only turns on or after YYYY-MM-DD")
    args = parser.parse_args()

    collector = Collector(args.since)
    scan_claude(collector)
    scan_codex(collector)

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "denominators.json").write_text(
        json.dumps({"|".join(k): v for k, v in collector.denominators.items()}, ensure_ascii=False)
    )
    with open(args.out / "hits.jsonl", "w") as fh:
        for hit in collector.hits:
            fh.write(json.dumps(hit, ensure_ascii=False) + "\n")
    turns = sum(collector.denominators.values())
    print(f"user turns: {turns}, candidate corrections: {len(collector.hits)} -> {args.out}")


if __name__ == "__main__":
    main()
