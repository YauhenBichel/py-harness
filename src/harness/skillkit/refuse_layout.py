"""Whether a change puts its code in the right file.

A new function in a module that already holds too many, a design-loop
write aimed at the god module, and a new file that hides a module from
the standard library. `CHANGE_RULES` in `act/gate.py` runs them in order.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from harness.task import looks_like_design_loop


def refuse_god_target(task: str, project: Path, action: str, path: str) -> str:
    """Design-loop writes go to a new one-function file, not the god module."""
    if not looks_like_design_loop(task) or action not in {"edit", "patch"}:
        return ""
    rel = (path or "").replace("\\", "/").lstrip("./")
    if not rel:
        return ""
    target = Path(project) / rel
    if not target.is_file():
        return ""
    try:
        text = target.read_text(encoding="utf-8")
    except OSError:
        return ""
    count = len(re.findall(r"^def ", text, re.MULTILINE))
    if count < 4:
        return ""
    return (
        f"SoC: {rel} already has {count} functions. "
        "Action: edit Path: pkg/<new_concern>.py with only the new function."
    )


_STDLIB = frozenset(sys.stdlib_module_names)


_SHADOW_ALLOWED = frozenset({"types", "typing", "test", "tests", "config"})


def refuse_stdlib_shadow(rel: str, original: str) -> str:
    """Refuse a new module whose name hides one from the standard library.

    Asked for a clamp helper, the model created `pkg/math.py`. Every later
    `import math` in that project then finds the new file, and the failure
    appears far from the change that caused it. Only new files are checked:
    a project that already has such a module is its own business.
    """
    if original.strip():
        return ""
    stem = Path(rel).stem
    if stem not in _STDLIB or stem in _SHADOW_ALLOWED:
        return ""
    return (
        f"{rel} would hide the standard library module {stem}. "
        f"Choose another name, such as {stem}_helpers.py."
    )


_TOP_LEVEL_DEFINITION = re.compile(
    r"^(?:async\s+)?(?:def|class)\s+(\w+)", re.MULTILINE
)


def adds_a_definition(original: str, draft: str) -> bool:
    """Whether the draft defines a top-level function or class the file lacks.

    The layout rules are about where new code goes. Judged on any `def`
    in the draft, they refused every change to a file that already held
    code: a run asked to add one field to a dict in a 330-line
    `scripts/bench.py` was refused for "library code" it never wrote
    (#159). A draft may be the whole file or only the new definitions,
    so this compares names, not counts.
    """
    before = set(_TOP_LEVEL_DEFINITION.findall(original))
    return any(
        name not in before for name in _TOP_LEVEL_DEFINITION.findall(draft)
    )


def refuse_layout(rel: str, original: str, draft: str) -> str:
    posix = rel.replace("\\", "/").lstrip("./")
    has_impl = adds_a_definition(original, draft)
    if posix.endswith("__init__.py") and has_impl:
        return (
            "SoC: __init__.py is exports only. "
            "Action: edit Path: pkg/<noun>.py with the function."
        )
    if (posix.startswith("scripts/") or "/scripts/" in posix) and has_impl:
        if "def main" not in draft:
            return "SoC: library code is not in scripts/. Use pkg/<noun>.py"
    if has_impl and original:
        count = len(re.findall(r"^def ", original, re.MULTILINE))
        if count >= 4:
            return (
                f"SoC: {posix} already has {count} functions. "
                "Action: edit Path: pkg/<new_concern>.py with only the new function."
            )
    return ""
