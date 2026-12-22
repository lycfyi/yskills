#!/usr/bin/env python3
"""Measure how whats-next runs actually go, from local Claude Code transcripts.

Read-only. Prints totals only, never any text from a session.

Usage: python3 scripts/measure-whats-next.py [--since YYYY-MM-DD] [--until YYYY-MM-DD]
                                             [--exclude SUBSTRING ...] [--root DIR]

Counts /whats-next commands (typed, or submitted by the hud mod), in UTC. For each run it looks
at what came before the first AskUserQuestion:
  recap     the user saw some text before the dialog
  verdict   that text says whether the session can be closed
  unanswered the dialog was dismissed, or the session ended on it

Claude Code may condense the text written before a tool call into one paragraph, shown with a
"summary" tag. The transcript stores that paragraph as a thinking block, not a text block, so a
readable thinking block counts as text the user saw. Counting only text blocks makes most recaps
look missing.
"""
import argparse
import datetime
import glob
import json
import multiprocessing as mp
import os
import re
import time
from concurrent.futures import ProcessPoolExecutor
from functools import partial

VERDICT = re.compile(
    r"可以关|先别关|别关|能关|不能关"
    r"|(safe|ready|ok|okay) to close|(can(no|')?t?|don't) (be closed|close)|not closable", re.I)
GENERIC = re.compile(
    r"(接下来|下一步|还要)(做什么|干什么|做点|顺手|你要我|要做)|接下来？|还要.{0,8}(什么|吗)"
    r"|what('s| is| should \w+ do)? next|anything else", re.I)
DISMISSED = re.compile(r"want to proceed|rejected|interrupted")
COMMAND = re.compile(r"<command-name>/?(?:[\w-]+:)?whats-next</command-name>")


def text_of(content) -> str:
    if isinstance(content, str):
        return content
    return " ".join(b.get("text", "") for b in content or []
                    if isinstance(b, dict) and b.get("type") == "text")


def scan(path: str, since: str, until: str) -> list[dict]:
    runs, cur, seen = [], None, set()
    with open(path, "rb") as f:
        for raw in f:
            # Cheap filter first: until a run is open, only its command line matters
            if cur is None and b"whats-next</command-name>" not in raw:
                continue
            try:
                d = json.loads(raw)
            except ValueError:
                continue
            kind, ts = d.get("type"), d.get("timestamp") or ""
            if kind not in ("user", "assistant") or d.get("isSidechain"):
                continue
            content = (d.get("message") or {}).get("content")
            if kind == "user":
                text = text_of(content)
                if COMMAND.search(text):
                    cur = None
                    if since <= ts < until and d.get("uuid") not in seen:
                        seen.add(d.get("uuid"))
                        cur = {"id": d.get("uuid"), "text": "", "ask": None, "question": "", "answer": None}
                        runs.append(cur)
                    continue
                if cur is None:
                    continue
                for b in content if isinstance(content, list) else []:
                    if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") == cur["ask"]:
                        cur["answer"] = json.dumps(b.get("content"), ensure_ascii=False)
                        cur = None
                        break
                # A new message from the user ends the run
                if cur is not None and text.strip() and not d.get("isMeta") and not text.startswith("<"):
                    cur = None
            elif cur is not None and cur["ask"] is None:
                for b in content if isinstance(content, list) else []:
                    if b.get("type") == "text":
                        cur["text"] += b["text"]
                    elif b.get("type") == "thinking":
                        cur["text"] += b.get("thinking") or ""
                    elif b.get("type") == "tool_use" and b.get("name") == "AskUserQuestion":
                        cur["ask"] = b["id"]
                        qs = (b.get("input") or {}).get("questions")
                        if isinstance(qs, list) and qs and isinstance(qs[0], dict):
                            cur["question"] = str(qs[0].get("question", ""))
                        break
    return [{
        "id": r["id"],
        "asked": r["ask"] is not None,
        "recap": bool(r["text"].strip()),
        "verdict_recap": bool(VERDICT.search(r["text"])),
        "generic": bool(GENERIC.search(r["question"])),
        "unanswered": r["answer"] is None or bool(DISMISSED.search(r["answer"])),
    } for r in runs]


def share(rows: list[dict], key) -> str:
    n = sum(1 for r in rows if (key(r) if callable(key) else r[key]))
    return f"{n}/{len(rows)}" + (f" ({n / len(rows):.0%})" if rows else "")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    default = (datetime.date.today() - datetime.timedelta(days=28)).isoformat()
    ap.add_argument("--since", default=default, help="UTC date or timestamp, inclusive (default: 28 days ago)")
    ap.add_argument("--until", default="9999", help="UTC date or timestamp, exclusive")
    ap.add_argument("--exclude", action="append", default=[], help="skip transcripts whose path contains this")
    ap.add_argument("--root", default="~/.claude/projects")
    a = ap.parse_args()

    start = time.time()
    oldest = datetime.datetime.fromisoformat(a.since[:10]).timestamp() - 86400
    files = [f for f in glob.glob(os.path.join(os.path.expanduser(a.root), "*", "*.jsonl"))
             if os.path.getmtime(f) >= oldest and not any(x in f for x in a.exclude)]
    with ProcessPoolExecutor(min(8, os.cpu_count() or 1), mp_context=mp.get_context("spawn")) as pool:
        found = [r for rows in pool.map(partial(scan, since=a.since, until=a.until), files, chunksize=8) for r in rows]
    # A resumed or forked session copies its history into a new file: count each run once
    runs = list({r["id"]: r for r in found}.values())

    asked = [r for r in runs if r["asked"]]
    print(f"transcripts {len(files)}, whats-next runs {len(runs)}, {time.time() - start:.1f}s")
    print("opened a dialog             ", share(runs, "asked"))
    print("of the runs with a dialog:")
    print("  recap before it           ", share(asked, "recap"))
    print("  verdict in the recap      ", share(asked, "verdict_recap"))
    print("  generic 'what next?'      ", share(asked, "generic"))
    print("  unanswered                ", share(asked, "unanswered"))
    print("    generic questions       ", share([r for r in asked if r["generic"]], "unanswered"))
    print("    specific questions      ", share([r for r in asked if not r["generic"]], "unanswered"))


if __name__ == "__main__":
    main()
