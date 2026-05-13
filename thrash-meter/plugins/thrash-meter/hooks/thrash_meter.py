#!/usr/bin/env python3
"""thrash-meter: a Stop hook that detects self-correction thrash in the last
assistant turn and acts as a circuit breaker during implementation.

Reads a Stop-hook event JSON from stdin (or from a file path passed via
``--self-test``), walks the transcript JSONL backwards to reconstruct the
turn, scores it against a weighted marker list, infers phase, and either
renders a passive ASCII gauge to stderr (exit 0) or trips the breaker
(exit 2) with an instructional message back to Claude.

Stdlib only. Fail open: any exception silently exits 0.
"""
from __future__ import annotations

import json
import os
import re
import sys
from typing import Iterable


MARKERS: list[tuple[str, int, str]] = [
    (r"\bscratch that\b", 3, "scratch that"),
    (r"\bi was wrong\b", 3, "i was wrong"),
    (r"\bon second thought\b", 3, "on second thought"),
    (r"\blet me reconsider\b", 3, "let me reconsider"),
    (r"\bturns out\b", 2, "turns out"),
    (r"\bactually,", 2, "actually,"),
    (r"\bwait,", 2, "wait,"),
    (r"\bhmm,", 2, "hmm,"),
    (r"\boh,", 1, "oh,"),
    (r"\bactually\b", 1, "actually"),
]

IMPLEMENT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}

GAUGE_WIDTH = 30

DEFAULT_BREAKER_THRESHOLD = 10


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def env_flag(name: str) -> bool:
    return os.environ.get(name, "") == "1"


def read_event() -> dict:
    if len(sys.argv) >= 3 and sys.argv[1] == "--self-test":
        with open(sys.argv[2], "r", encoding="utf-8") as f:
            return json.load(f)
    return json.load(sys.stdin)


def iter_transcript(path: str) -> Iterable[dict]:
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def _content_blocks(entry: dict) -> list:
    msg = entry.get("message") or {}
    content = msg.get("content")
    if isinstance(content, list):
        return content
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return []


def _is_tool_result_wrapper(entry: dict) -> bool:
    """A user entry whose content is a list of only tool_result blocks is a
    tool-result wrapper, not a real user turn."""
    if entry.get("type") != "user":
        return False
    msg = entry.get("message") or {}
    content = msg.get("content")
    if not isinstance(content, list) or not content:
        return False
    return all(
        isinstance(b, dict) and b.get("type") == "tool_result" for b in content
    )


def collect_last_turn(entries: list[dict]) -> tuple[str, set[str]]:
    """Walk backwards from the end of the transcript. Collect text and
    tool_use names from assistant entries until we hit a real user message.
    Tool-result-wrapper user entries are part of the same turn and should be
    skipped (not treated as a boundary)."""
    texts: list[str] = []
    tools: set[str] = set()
    for entry in reversed(entries):
        etype = entry.get("type")
        if etype == "assistant":
            for block in _content_blocks(entry):
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                if btype == "text":
                    t = block.get("text")
                    if isinstance(t, str):
                        texts.append(t)
                elif btype == "tool_use":
                    name = block.get("name")
                    if isinstance(name, str):
                        tools.add(name)
            continue
        if etype == "user":
            if _is_tool_result_wrapper(entry):
                continue
            break
        # system or unknown — skip
    texts.reverse()
    return ("\n".join(texts), tools)


def score_text(text: str) -> tuple[int, list[tuple[str, int]]]:
    total = 0
    hits: list[tuple[str, int]] = []
    if not text:
        return 0, hits
    # Sort by weight desc so heavier markers consume their text first; we
    # blank matches out as we go so "actually," doesn't double-count as
    # "actually".
    remaining = text
    for pattern, weight, label in MARKERS:
        rx = re.compile(pattern, re.IGNORECASE)
        matches = list(rx.finditer(remaining))
        if not matches:
            continue
        count = len(matches)
        total += weight * count
        hits.append((label, count))
        remaining = rx.sub(" " * 1, remaining)
    return total, hits


def infer_phase(tools: set[str]) -> str:
    return "implement" if tools & IMPLEMENT_TOOLS else "plan"


def label_for(phase: str, score: int) -> tuple[str, str]:
    """Return (label, color) where color is 'green', 'yellow', or 'red'."""
    if phase == "implement":
        if score <= 4:
            return ("STEADY", "green")
        if score <= 10:
            return ("WOBBLING", "yellow")
        return ("THRASHING", "red")
    if score <= 10:
        return ("EXPLORING", "green")
    if score <= 20:
        return ("WANDERING", "yellow")
    return ("LOST", "red")


def gauge_bar(score: int, max_score: int = 20) -> str:
    filled = min(GAUGE_WIDTH, int(round(GAUGE_WIDTH * (score / max_score)))) if max_score else 0
    if score > 0 and filled == 0:
        filled = 1
    filled = max(0, min(GAUGE_WIDTH, filled))
    return "█" * filled + "░" * (GAUGE_WIDTH - filled)


ANSI = {
    "green": "\033[32m",
    "yellow": "\033[33m",
    "red": "\033[31m",
    "reset": "\033[0m",
}


def colorize(s: str, color: str) -> str:
    if env_flag("THRASH_NO_COLOR"):
        return s
    if not sys.stderr.isatty() and os.environ.get("THRASH_FORCE_COLOR") != "1":
        return s
    code = ANSI.get(color)
    if not code:
        return s
    return f"{code}{s}{ANSI['reset']}"


def render_passive_gauge(score: int, phase: str, label: str, color: str) -> str:
    bar = gauge_bar(score)
    body = f"[{bar}] thrash={score} phase={phase} — {label}"
    return colorize(body, color)


def breaker_message(score: int, hits: list[tuple[str, int]], threshold: int) -> str:
    hit_summary = ", ".join(f"{name}×{n}" for name, n in hits) or "(none)"
    return (
        "thrash-meter: circuit breaker tripped.\n"
        f"Discovery markers fired heavily this turn (score={score}, "
        f"threshold={threshold}, phase=implement).\n"
        f"Markers: {hit_summary}\n"
        "\n"
        "Stop implementing. Before you continue:\n"
        "  1. Summarize what you just learned that contradicts the plan you "
        "started this turn with.\n"
        "  2. Ask the user whether to revise the plan, or to keep going.\n"
        "  3. Do not edit any more files until you have an answer.\n"
    )


def main() -> int:
    try:
        event = read_event()
    except Exception:
        return 0

    transcript_path = event.get("transcript_path")
    stop_hook_active = bool(event.get("stop_hook_active", False))
    if not transcript_path or not isinstance(transcript_path, str):
        return 0

    try:
        entries = list(iter_transcript(transcript_path))
    except FileNotFoundError:
        return 0
    except Exception:
        return 0

    try:
        text, tools = collect_last_turn(entries)
        score, hits = score_text(text)
        phase = infer_phase(tools)
        label, color = label_for(phase, score)
    except Exception:
        return 0

    threshold = env_int("THRASH_BREAKER_THRESHOLD", DEFAULT_BREAKER_THRESHOLD)

    if phase == "implement" and score >= threshold and not stop_hook_active:
        sys.stderr.write(breaker_message(score, hits, threshold) + "\n")
        return 2

    if not env_flag("THRASH_QUIET"):
        sys.stderr.write(render_passive_gauge(score, phase, label, color) + "\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
