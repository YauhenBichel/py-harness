#!/usr/bin/env python3
"""One-turn probe: how this model uses a skill. No writes to the fixture.

Uses `harness.agent.prompt.build_preamble`, the same builder the real loop
uses, and the same system prompt and memory the loop hands the model, so
what this measures is what the loop actually sends.

The fixture is copied into a temporary folder first. The preamble may
apply a mechanical fix or a package scaffold, exactly as the loop does,
and that must not land in `eval/fixtures/`. The temporary path is taken
out of everything the probe returns, so a pasted result names no folder
on the machine that ran it.

  PYTHONPATH=src python3.13 scripts/measure/skill_probe.py \\
    --project eval/fixtures/add_feature_pkg \\
    --skill add-feature "add a function multiply(a, b) and a unit test"

The research scripts next to this one (`probe_*.py`) call `probe()`.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from collections.abc import Callable, Mapping
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from finetune.everyday import DEFAULT_EVERYDAY_OLLAMA  # noqa: E402
from harness.act.parse import parse_turn_smart  # noqa: E402
from harness.agent.options import AgentOptions  # noqa: E402
from harness.agent.prompt import build_preamble  # noqa: E402
from harness.memory import Conversation  # noqa: E402
from harness.model.engine import make_generate  # noqa: E402
from harness.model.ollama_generate import CONTEXT_TOKENS, OllamaGenerate  # noqa: E402
from harness.task import looks_like_question, looks_like_ship  # noqa: E402

PROJECT_MARK = "<project>"
DRAFT_HEAD = 240
DRAFT_KEEP = 1600
# A probe scores the first Action, which comes in the first few lines.
# On a shared GPU one 8B turn can take minutes, so the probe waits longer
# than the loop's 180 s and stops the reply at `max_tokens`.
PROBE_TIMEOUT = 900.0

Generate = Callable[[str], str]
MakeGenerate = Callable[[str, int, str, str, Conversation], Generate]


class CappedOllama(OllamaGenerate):
    """The loop's Ollama call, with the reply stopped at `max_tokens`."""

    def __init__(self, model: str, system: str, max_tokens: int) -> None:
        super().__init__(model, system, timeout=PROBE_TIMEOUT)
        self.max_tokens = max_tokens

    def body(self, messages: list[dict[str, str]]) -> dict[str, object]:
        body = super().body(messages)
        options = {"num_ctx": self.num_ctx, "num_predict": self.max_tokens}
        return {**body, "options": options}


def _engine_generate(
    engine: str, max_tokens: int, model: str, system: str, memory: Conversation
) -> Generate:
    if engine == "ollama":
        backend = CappedOllama(model, system, max_tokens)
        return lambda prompt: backend.send(memory.messages(prompt))
    _label, generate = make_generate(
        engine, max_tokens, model=model, system=system, memory=memory
    )
    return generate


def scrub(text: str, *roots: Path) -> str:
    """Take the probe's temporary folder out of `text`."""
    for root in roots:
        for form in {str(root), str(root.resolve())}:
            text = text.replace(form, PROJECT_MARK)
    return text


def probe(
    project: Path,
    task: str,
    *,
    model: str = DEFAULT_EVERYDAY_OLLAMA,
    skills: tuple[str, ...] = (),
    scope: str = "",
    max_tokens: int = 400,
    prelude: bool = True,
    engine: str = "ollama",
    skill_overrides: Mapping[str, str] | None = None,
    make: MakeGenerate = _engine_generate,
) -> dict[str, object]:
    """One first turn on a copy of `project`. Returns the parsed Action.

    `skill_overrides` maps a skill name to a SKILL.md body written into
    the copy's own `skills/` folder, which outranks the kit copy. That is
    how an A/B of a skill body runs without touching `skills/`.
    """
    with tempfile.TemporaryDirectory(prefix="skill-probe-") as tmp:
        copy = Path(tmp) / "project"
        shutil.copytree(
            project, copy, ignore=shutil.ignore_patterns("__pycache__", ".git")
        )
        for name, body in (skill_overrides or {}).items():
            folder = copy / "skills" / name
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "SKILL.md").write_text(body, encoding="utf-8")
        options = AgentOptions(
            project=copy,
            task=task,
            scope=scope,
            skills=skills,
            model=model,
            max_tokens=max_tokens,
            engine=engine,
        )
        pre = build_preamble(options)
        prompt = pre.prompt
        if not prelude and pre.pre_text:
            prompt = prompt.replace(f"{pre.pre_text}\n\n", "")
        system = pre.system or options.system or ""
        memory = Conversation(budget_tokens=CONTEXT_TOKENS, system=system)
        generate = make(engine, max_tokens, model, system, memory)
        started = time.monotonic()
        draft = generate(prompt) or ""
        seconds = round(time.monotonic() - started, 1)
        turn = parse_turn_smart(
            draft, question=looks_like_question(task), ship=looks_like_ship(task)
        )
        draft = scrub(draft, copy, Path(tmp))
        return {
            "model": model,
            "task": task,
            "fixture": project.name,
            "skills": [item.name for item in pre.skills],
            "prelude": bool(pre.pre_text) and prelude,
            "autofix": bool(pre.autofix),
            "action": turn.action if turn else None,
            "path": scrub(turn.path, copy, Path(tmp)) if turn else "",
            "query": turn.query if turn else "",
            "find": bool(turn.find) if turn else False,
            "append": bool(turn.append) if turn else False,
            "seconds": seconds,
            "draft_head": draft[:DRAFT_HEAD],
            "draft": draft[:DRAFT_KEEP],
        }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("task")
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--scope", default="")
    parser.add_argument("--skill", action="append", default=[])
    parser.add_argument("--model", default=DEFAULT_EVERYDAY_OLLAMA)
    parser.add_argument("--engine", default="ollama", choices=("ollama", "openai"))
    parser.add_argument("--max-tokens", type=int, default=400)
    parser.add_argument("--no-prelude", action="store_true")
    args = parser.parse_args()
    row = probe(
        args.project,
        args.task,
        model=args.model,
        skills=tuple(args.skill),
        scope=args.scope,
        max_tokens=args.max_tokens,
        prelude=not args.no_prelude,
        engine=args.engine,
    )
    row.pop("draft")
    print(json.dumps(row, indent=2))


if __name__ == "__main__":
    main()
