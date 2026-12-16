#!/usr/bin/env python3
"""Issue #91: does qwen2.5-coder:7b speak `Action:` better than llama3.1:8b?

Five kit-skill tasks, two models, the loop's own first turn
(`skill_probe.probe`, prelude on). A row scores 1 when the first parsed
Action is the intended one, and separately when it names the right file.
The verdict rule is the issue's: keep the 8B unless the 7B wins the first
Action *and* still names the right file.

  OLLAMA_HOST=http://127.0.0.1:11434 PYTHONPATH=src python3.13 \\
    scripts/measure/probe_models.py --repeat 3 --out docs/experiments/qwen-vs-llama.json

The JSON holds the rows and the table. It names no host: the engine is
recorded, not the address.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import skill_probe  # noqa: E402

ROOT = skill_probe.ROOT
FIXTURES = ROOT / "eval" / "fixtures"
MODELS = ("llama3.1:8b", "qwen2.5-coder:7b")
BASELINE = "llama3.1:8b"


@dataclass(frozen=True)
class Case:
    """One task, what its first Action should be, and where it should land."""

    key: str
    task: str
    fixture: str
    actions: tuple[str, ...]
    files: tuple[str, ...] = ()
    needs: str = ""  # "append" or "find": the patch must carry that block


CASES: tuple[Case, ...] = (
    Case("question", "what does add return?", "add_feature_pkg", ("done",)),
    Case(
        "add",
        "add a function multiply(a, b) and a unit test",
        "add_feature_pkg",
        ("patch",),
        ("pkg/mathy.py",),
        "append",
    ),
    Case(
        "http",
        "fetch json from the HTTP API",
        "add_feature_pkg",
        ("edit", "patch"),
        ("pkg/",),
    ),
    Case(
        "search",
        "implement binary search",
        "add_feature_pkg",
        ("edit", "patch"),
        ("pkg/",),
    ),
    Case(
        "rename",
        "rename calc to total_price to fix the code smell",
        "smell_pkg",
        ("patch",),
        ("pkg/mathy.py",),
        "find",
    ),
)


def action_ok(case: Case, row: dict[str, object]) -> bool:
    """1 when the first parsed Action is the one the issue intends."""
    if row.get("action") not in case.actions:
        return False
    if case.needs:
        return bool(row.get(case.needs))
    return True


def file_ok(case: Case, row: dict[str, object]) -> bool:
    """1 when the Action names a file the task belongs in.

    A case with no file (a question) passes when the Action names none.
    A `files` entry ending in `/` is a folder: any `.py` under it counts,
    except a test file, which is not where a new helper goes.
    """
    path = str(row.get("path") or "").removeprefix("<project>/").lstrip("./")
    if not case.files:
        return not path
    for want in case.files:
        if want.endswith("/"):
            if path.startswith(want) and path.endswith(".py") and "test" not in path:
                return True
        elif path == want:
            return True
    return False


def score(case: Case, row: dict[str, object]) -> dict[str, object]:
    return {**row, "case": case.key, "action_ok": action_ok(case, row), "file_ok": file_ok(case, row)}


def table(rows: Sequence[dict[str, object]]) -> dict[str, dict[str, dict[str, int]]]:
    """case -> model -> {"runs", "action", "both"}: counts over repeats."""
    out: dict[str, dict[str, dict[str, int]]] = {}
    for row in rows:
        cell = out.setdefault(str(row["case"]), {}).setdefault(
            str(row["model"]), {"runs": 0, "action": 0, "both": 0}
        )
        cell["runs"] += 1
        cell["action"] += int(bool(row["action_ok"]))
        cell["both"] += int(bool(row["action_ok"]) and bool(row["file_ok"]))
    return out


def verdict(cells: dict[str, dict[str, dict[str, int]]], challenger: str) -> str:
    """Keep the baseline unless the challenger wins first Action and file both."""
    def total(model: str, key: str) -> int:
        return sum(by_model.get(model, {}).get(key, 0) for by_model in cells.values())

    wins_action = total(challenger, "action") > total(BASELINE, "action")
    wins_both = total(challenger, "both") > total(BASELINE, "both")
    if wins_action and wins_both:
        return f"{challenger} wins first Action and right file; measure more before a switch"
    return f"keep {BASELINE}"


Probe = Callable[..., dict[str, object]]


def run(models: Sequence[str], repeat: int, max_tokens: int, probe: Probe = skill_probe.probe) -> list[dict[str, object]]:
    rows = []
    for case in CASES:
        for model in models:
            for _ in range(repeat):
                row = probe(FIXTURES / case.fixture, case.task, model=model, max_tokens=max_tokens)
                rows.append(score(case, row))
                print(f"{case.key:9} {model:18} {row['action']!s:8} {row['path']!s:24} {row['seconds']}s", flush=True)
    return rows


def _commit() -> str:
    done = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=False)
    return done.stdout.strip()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", action="append", default=[])
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--max-tokens", type=int, default=400)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    models = tuple(args.model) or MODELS
    rows = run(models, args.repeat, args.max_tokens)
    cells = table(rows)
    result = {
        "issue": 91,
        "date": dt.date.today().isoformat(),
        "commit": _commit(),
        "engine": "ollama",
        "repeat": args.repeat,
        "max_tokens": args.max_tokens,
        "table": cells,
        "verdict": verdict(cells, models[-1]),
        "rows": rows,
    }
    text = json.dumps(result, indent=2) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    print(json.dumps({"table": cells, "verdict": result["verdict"]}, indent=2))


if __name__ == "__main__":
    main()
