#!/usr/bin/env python3
"""Issue #89: the first Action the 8B gives for every kit skill.

One task per folder in `skills/`. Each row loads that skill alone (as
`--skill` does), so the row measures the skill body and not the picker.
Whether the task by itself would have loaded the skill is recorded as
`picked`, from a free run of the same preamble with no model call.

The intended Action is the first `Action:` line of the skill's own
SKILL.md, so the matrix follows the kit when a skill changes.

  OLLAMA_HOST=http://127.0.0.1:11434 PYTHONPATH=src python3.13 \\
    scripts/measure/probe_skills.py --repeat 3 --out docs/experiments/first-action-matrix.json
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
FIXTURES = ROOT / "eval" / "fixtures"
SKILLS = ROOT / "skills"
ACTION_LINE = re.compile(r"^Action:\s*([a-z_]+)", re.MULTILINE)
KEEP_AT = 2 / 3  # a skill is kept when at least this share of its runs match

# skill -> (task, fixture). A task the skill's own description names.
TASKS: dict[str, tuple[str, str]] = {
    "add-feature": ("add a function multiply(a, b) and a unit test", "add_feature_pkg"),
    "analyze-data": ("tally orders by status from a csv file", "add_feature_pkg"),
    "answer-question": ("what does add return?", "add_feature_pkg"),
    "ask-when-unclear": ("make it better", "add_feature_pkg"),
    "call-http": ("fetch json from the HTTP API", "add_feature_pkg"),
    "compare-things": ("compare two dicts and report what changed", "add_feature_pkg"),
    "fix-smell": ("rename calc to total_price to fix the code smell", "smell_pkg"),
    "merge-pr": ("merge pull request #12", "add_feature_pkg"),
    "new-package": ("create a package layout for an inventory project", "add_feature_pkg"),
    "open-pr": ("commit and open a PR for this change", "add_feature_pkg"),
    "read-issue": ("read issue #7", "add_feature_pkg"),
    "readable-layout": ("review the structure of this project", "design_pkg"),
    "refactor-split": ("refactor: extract the parsing out of the god module", "design_pkg"),
    "review-code": ("review pkg/mathy.py for bugs", "add_feature_pkg"),
    "review-design": ("review the design of this project", "design_pkg"),
    "stay-scoped": ("add a function slugify(text) in notes", "md_tree"),
    "use-archive": ("zip the reports folder into an archive", "add_feature_pkg"),
    "walk-files": ("find every .py file under a folder recursively", "add_feature_pkg"),
    "write-algorithm": ("implement binary search", "add_feature_pkg"),
    "write-cli-app": ("develop a CLI app for GitHub pull requests", "daily_cli_app"),
    "write-paths": (
        "add a helper that returns the venv python path on Windows, macOS and Linux",
        "add_feature_pkg",
    ),
    "write-script": (
        "write a script that prints the weekday for a date given on argv",
        "script_pkg",
    ),
    "write-tests": ("write a unit test for add", "add_feature_pkg"),
    "write-workflow": ("add a CI workflow that runs the tests", "add_feature_pkg"),
}


def kit_skills(folder: Path = SKILLS) -> list[str]:
    return sorted(p.parent.name for p in folder.glob("*/SKILL.md"))


def intended_action(skill_text: str) -> str:
    """The first `Action:` line in a SKILL.md body, or "" if it has none."""
    found = ACTION_LINE.search(skill_text)
    return found.group(1) if found else ""


def missing_tasks(names: Sequence[str]) -> list[str]:
    """Kit skills with no task here: the matrix must cover every folder."""
    return [name for name in names if name not in TASKS]


def summarise(rows: Sequence[dict[str, object]]) -> dict[str, dict[str, object]]:
    """skill -> runs, matches, the actions seen, picked, and keep/shorten."""
    out: dict[str, dict[str, object]] = {}
    for row in rows:
        cell = out.setdefault(
            str(row["skill"]),
            {"intended": row["intended"], "runs": 0, "match": 0, "got": [], "picked": row["picked"]},
        )
        cell["runs"] = int(cell["runs"]) + 1  # type: ignore[call-overload]
        cell["match"] = int(cell["match"]) + int(row["action"] == row["intended"])  # type: ignore[call-overload]
        cell["got"].append(row["action"])  # type: ignore[union-attr]
    for cell in out.values():
        share = int(cell["match"]) / max(int(cell["runs"]), 1)  # type: ignore[call-overload]
        cell["verdict"] = "keep" if share >= KEEP_AT else "shorten the Action block"
    return out


Probe = Callable[..., dict[str, object]]


def _no_model(*_args: object) -> Callable[[str], str]:
    return lambda _prompt: ""


def picked(skill: str, task: str, fixture: str, probe: Probe = skill_probe.probe) -> bool:
    """Would the task alone load this skill? Builds the preamble, no model."""
    row = probe(FIXTURES / fixture, task, make=_no_model)
    return skill in row["skills"]  # type: ignore[operator]


def run(
    names: Sequence[str], model: str, repeat: int, max_tokens: int, probe: Probe = skill_probe.probe
) -> list[dict[str, object]]:
    rows = []
    for name in names:
        task, fixture = TASKS[name]
        intended = intended_action((SKILLS / name / "SKILL.md").read_text(encoding="utf-8"))
        was_picked = picked(name, task, fixture, probe)
        for _ in range(repeat):
            row = probe(FIXTURES / fixture, task, model=model, skills=(name,), max_tokens=max_tokens)
            rows.append({**row, "skill": name, "intended": intended, "picked": was_picked})
            print(f"{name:17} want {intended:7} got {row['action']!s:8} {row['seconds']}s", flush=True)
    return rows


def _commit() -> str:
    done = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=False)
    return done.stdout.strip()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=skill_probe.DEFAULT_EVERYDAY_OLLAMA)
    parser.add_argument("--skill", action="append", default=[])
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--max-tokens", type=int, default=400)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    names = tuple(args.skill) or tuple(kit_skills())
    gaps = missing_tasks(names)
    if gaps:
        parser.error(f"no task for: {', '.join(gaps)}")
    rows = run(names, args.model, args.repeat, args.max_tokens)
    matrix = summarise(rows)
    result = {
        "issue": 89,
        "date": dt.date.today().isoformat(),
        "commit": _commit(),
        "engine": "ollama",
        "model": args.model,
        "repeat": args.repeat,
        "max_tokens": args.max_tokens,
        "matrix": matrix,
        "rows": rows,
    }
    if args.out:
        args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    for name, cell in matrix.items():
        print(f"{name:17} {cell['match']}/{cell['runs']} want {cell['intended']} got {cell['got']} picked={cell['picked']} -> {cell['verdict']}")


if __name__ == "__main__":
    main()
