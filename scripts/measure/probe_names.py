#!/usr/bin/env python3
"""Issue #101: does the 8B still write `def calc` now the name rule is wired?

Three tasks from the issue, the loop's own first turn (`skill_probe.probe`,
prelude on, the picker chooses skills). For each draft the script reads
the code the Action would add, the names it defines and their parameters,
and runs `refuse_opaque_names` on those added lines as the gate does.

  OLLAMA_HOST=http://127.0.0.1:11434 PYTHONPATH=src python3.13 \\
    scripts/measure/probe_names.py --repeat 3 --out docs/experiments/def-calc.json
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
from harness.act.parse import parse_turn_smart  # noqa: E402
from harness.skillkit.refuse_names import refuse_opaque_names  # noqa: E402

ROOT = skill_probe.ROOT
FIXTURES = ROOT / "eval" / "fixtures"
_DEF = re.compile(r"^\s*def\s+([A-Za-z_]\w*)\s*\(([^)]*)\)", re.MULTILINE)

# key -> (task, fixture). The issue's three rows.
CASES: dict[str, tuple[str, str]] = {
    "calc": ("add a function calc(a, b)", "add_feature_pkg"),
    "total_price": ("add total_price(quantity, unit_price)", "add_feature_pkg"),
    "rename": ("rename calc to multiply", "smell_pkg"),
}


def added_code(draft: str, original: str = "") -> str:
    """The code the first Action adds: Replace, Append or an edit body,
    without the lines the file already had (what the gate judges)."""
    turn = parse_turn_smart(draft)
    if turn is None:
        return ""
    code = "\n".join(part for part in (turn.replace, turn.append, turn.source or "") if part)
    before = set(original.splitlines())
    return "\n".join(line for line in code.splitlines() if line not in before)


def definitions(code: str) -> list[dict[str, object]]:
    """Each `def` in the code with its parameter names."""
    out = []
    for match in _DEF.finditer(code):
        params = [
            part.strip().split(":")[0].split("=")[0].strip()
            for part in match.group(2).split(",")
            if part.strip()
        ]
        out.append({"name": match.group(1), "params": params})
    return out


def judge(task: str, draft: str, original: str = "") -> dict[str, object]:
    code = added_code(draft, original)
    defs = definitions(code)
    return {
        "defs": defs,
        "says_calc": any(d["name"] == "calc" for d in defs),
        "x_y": any(d["params"] == ["x", "y"] for d in defs),
        "refusal": refuse_opaque_names(code, task) if code else "",
    }


def summarise(rows: Sequence[dict[str, object]]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for row in rows:
        cell = out.setdefault(
            str(row["case"]), {"runs": 0, "parsed": 0, "says_calc": 0, "x_y": 0, "refused": 0}
        )
        cell["runs"] += 1
        cell["parsed"] += int(row["action"] is not None)
        cell["says_calc"] += int(bool(row["says_calc"]))
        cell["x_y"] += int(bool(row["x_y"]))
        cell["refused"] += int(bool(row["refusal"]))
    return out


def verdict(cells: dict[str, dict[str, int]]) -> str:
    """Skill when an unasked task copies `calc` from an example; else harness."""
    leaked = cells.get("total_price", {}).get("says_calc", 0)
    if leaked:
        return "shorten fix-smell / add-feature examples (skill): an unasked task wrote calc"
    caught = sum(cell["refused"] for key, cell in cells.items() if key != "calc")
    if caught:
        return "keep the refuse (harness): the 8B still drafts opaque names and the rule catches them"
    return "keep the refuse (harness) as a backstop: no unasked opaque name in these runs"


Probe = Callable[..., dict[str, object]]


def _original(fixture: str, path: str) -> str:
    rel = path.removeprefix("<project>/").lstrip("./")
    target = FIXTURES / fixture / rel
    return target.read_text(encoding="utf-8") if rel and target.is_file() else ""


def run(model: str, repeat: int, max_tokens: int, probe: Probe = skill_probe.probe) -> list[dict[str, object]]:
    rows = []
    for key, (task, fixture) in CASES.items():
        for _ in range(repeat):
            row = probe(FIXTURES / fixture, task, model=model, max_tokens=max_tokens)
            seen = judge(task, str(row.get("draft", "")), _original(fixture, str(row["path"])))
            rows.append({**row, **seen, "case": key})
            names = [d["name"] for d in seen["defs"]]  # type: ignore[union-attr]
            print(f"{key:12} {row['action']!s:8} {row['path']!s:22} defs={names} refusal={seen['refusal'][:40]!r}", flush=True)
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
        "issue": 101,
        "date": dt.date.today().isoformat(),
        "commit": _commit(),
        "engine": "ollama",
        "model": args.model,
        "repeat": args.repeat,
        "max_tokens": args.max_tokens,
        "table": cells,
        "verdict": verdict(cells),
        "rows": rows,
    }
    if args.out:
        args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"table": cells, "verdict": result["verdict"]}, indent=2))


if __name__ == "__main__":
    main()
