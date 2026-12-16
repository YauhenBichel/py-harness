#!/usr/bin/env python3
"""Issue #90: does a generic algorithm skill parse worse than the baked one?

Control is `skills/write-algorithm/SKILL.md` as it is: a whole binary
search to copy. Generic is the same skill with the function taken out:
`Action: edit`, `Path: pkg/<noun>.py` and a three-line stub. The generic
body is written into the probe's temporary copy only; the kit is not
changed. Two tasks, the skill loaded alone, prelude on.

  OLLAMA_HOST=http://127.0.0.1:11434 PYTHONPATH=src python3.13 \\
    scripts/measure/probe_algorithm.py --repeat 3 --out docs/experiments/generic-algorithm.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import skill_probe  # noqa: E402

ROOT = skill_probe.ROOT
FIXTURE = ROOT / "eval" / "fixtures" / "add_feature_pkg"
SKILL = "write-algorithm"
PARSE_OK = frozenset({"edit", "patch"})
KEEP_AT = 2 / 3
_DEF = re.compile(r"^\s*(?:def|class)\s+([A-Za-z_]\w*)", re.MULTILINE)

GENERIC = """---
name: write-algorithm
description: Adds one named algorithm (binary search, stack, tally of edges) plus a later AAA test. Use for data structures and algorithms.
---

One function or class, named for the algorithm the task names. Readable names. Return a useful value. Do not write the test in this Action.

Action: edit
Path: pkg/<noun>.py
def <verb_noun>(items: list[int]) -> int:
    \"\"\"The algorithm the task names.\"\"\"
    ...
"""

VARIANTS: dict[str, dict[str, str]] = {"control": {}, "generic": {SKILL: GENERIC}}

# key -> (task, words one of which the new name or path should carry)
TASKS: dict[str, tuple[str, tuple[str, ...]]] = {
    "search": ("implement binary search", ("search", "index", "binary", "bisect")),
    "stack": ("implement a stack", ("stack",)),
}


def names_in(draft: str) -> list[str]:
    return _DEF.findall(draft)


def named_ok(row: dict[str, object], words: Sequence[str]) -> bool:
    """The path or a new name says what the task asked for (#86: not index_of for a stack)."""
    text = " ".join([str(row.get("path", "")), *names_in(str(row.get("draft", "")))]).lower()
    return any(word in text for word in words)


def summarise(rows: Sequence[dict[str, object]]) -> dict[str, dict[str, dict[str, object]]]:
    """variant -> task -> runs, parsed, named, the paths seen."""
    out: dict[str, dict[str, dict[str, object]]] = {}
    for row in rows:
        cell = out.setdefault(str(row["variant"]), {}).setdefault(
            str(row["case"]), {"runs": 0, "parsed": 0, "named": 0, "paths": []}
        )
        cell["runs"] = int(cell["runs"]) + 1  # type: ignore[call-overload]
        cell["parsed"] = int(cell["parsed"]) + int(bool(row["parse_ok"]))  # type: ignore[call-overload]
        cell["named"] = int(cell["named"]) + int(bool(row["named_ok"]))  # type: ignore[call-overload]
        cell["paths"].append(row.get("path", ""))  # type: ignore[union-attr]
    return out


def verdict(cells: dict[str, dict[str, dict[str, object]]]) -> str:
    """Generic must parse on every task about as often as the baked skill."""
    generic = cells.get("generic", {})
    if not generic:
        return "keep the baked binary search (narrow the picker, option 2 on #86)"
    for cell in generic.values():
        if int(cell["parsed"]) / max(int(cell["runs"]), 1) < KEEP_AT:  # type: ignore[call-overload]
            return "keep the baked binary search (narrow the picker, option 2 on #86)"
    return "a generic skill still parses, so #86 can retarget names"


Probe = Callable[..., dict[str, object]]


def run(model: str, repeat: int, max_tokens: int, probe: Probe = skill_probe.probe) -> list[dict[str, object]]:
    rows = []
    for variant, overrides in VARIANTS.items():
        for key, (task, words) in TASKS.items():
            for _ in range(repeat):
                row = probe(
                    FIXTURE, task, model=model, skills=(SKILL,), max_tokens=max_tokens,
                    skill_overrides=overrides,
                )
                scored = {
                    **row,
                    "variant": variant,
                    "case": key,
                    "parse_ok": row["action"] in PARSE_OK,
                    "named_ok": named_ok(row, words),
                    "names": names_in(str(row.get("draft", ""))),
                }
                rows.append(scored)
                print(f"{variant:8} {key:7} {row['action']!s:8} {row['path']!s:24} {scored['names']}", flush=True)
    return rows


def _commit() -> str:
    done = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=False)
    return done.stdout.strip()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=skill_probe.DEFAULT_EVERYDAY_OLLAMA)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--max-tokens", type=int, default=400)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    rows = run(args.model, args.repeat, args.max_tokens)
    cells = summarise(rows)
    result = {
        "issue": 90,
        "date": dt.date.today().isoformat(),
        "commit": _commit(),
        "engine": "ollama",
        "model": args.model,
        "repeat": args.repeat,
        "max_tokens": args.max_tokens,
        "generic_body": GENERIC,
        "table": cells,
        "verdict": verdict(cells),
        "rows": rows,
    }
    if args.out:
        args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"table": cells, "verdict": result["verdict"]}, indent=2))


if __name__ == "__main__":
    main()
