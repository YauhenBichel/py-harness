"""Whether the names in a change say what they are.

Opaque parameters and module names, a definition a task needed that the
draft dropped or left unbound, and a rename that stopped half way. Each
rule reads a draft and answers with a refusal or nothing; `CHANGE_RULES`
in `act/gate.py` runs them in order.
"""

from __future__ import annotations

import re
from pathlib import Path

from harness.scan.names import new_undefined, undefined_names
from harness.task import (
    looks_like_bugfix,
    looks_like_fix_smell,
    question_symbol,
    rename_pair,
    smell_symbol,
)


_DEF = re.compile(r"^def\s+([A-Za-z_]\w*)\s*\(", re.MULTILINE)


_CLASS = re.compile(r"^class\s+([A-Za-z_]\w*)", re.MULTILINE)


_OK_PARAM = frozenset({"self", "cls", "i", "j", "k"})


_OPAQUE = frozenset(
    {
        "btn",
        "calc",
        "data",
        "do",
        "fn",
        "foo",
        "bar",
        "baz",
        "func",
        "helper",
        "mgr",
        "misc",
        "obj",
        "proc",
        "stuff",
        "temp",
        "thing",
        "tmp",
        "util",
        "val",
        "var",
    }
)


def _opaque_param(draft: str, asked: frozenset[str] = frozenset()) -> str:
    for match in re.finditer(r"^def\s+\w+\s*\((.*?)\)", draft, re.MULTILINE | re.DOTALL):
        for part in match.group(1).split(","):
            token = part.strip()
            if not token or token.startswith("*"):
                continue
            name = token.split(":")[0].split("=")[0].strip()
            if name in _OK_PARAM or name in asked:
                continue
            if len(name) == 1 or name in _OPAQUE:
                return (
                    f"opaque parameter {name}. Use a readable noun "
                    f"(quantity, unit_price), not x or tmp."
                )
    return ""


# A task that spells a signature has chosen the names in it. `add a
# function double(n) that returns n times two` asks for `n`, and a rule
# that refuses `n` there is arguing with the person who typed it.
_SIGNATURE = re.compile(r"\b([a-zA-Z_]\w*)\s*\(([^)]*)\)")


def names_the_task_asked_for(task: str) -> frozenset[str]:
    """Every function and parameter name the task spells out itself."""
    asked: set[str] = set()
    for match in _SIGNATURE.finditer(task or ""):
        asked.add(match.group(1))
        for part in match.group(2).split(","):
            name = part.strip().split(":")[0].split("=")[0].strip()
            if name and name.isidentifier():
                asked.add(name)
    return frozenset(asked)


def refuse_opaque_names(draft: str, task: str = "") -> str:
    """Refuse a name nobody can read, unless the task asked for it.

    This rule was written and tested, and nothing ever called it. It sat
    from the test that checks every draft rule is in the table, behind a
    comment saying it was "called from the draft rules themselves",
    which was not true.

    Wiring it as it stood would have refused the benchmark's own tier-1
    case: the task is `add a function double(n) that returns n times
    two`, and `n` is the parameter the task names. Refusing a draft for
    doing what it was told is worse than not checking at all, and is
    the likeliest reason this was left dead rather than fixed.
    """
    if not draft.strip():
        return ""
    asked = names_the_task_asked_for(task)
    for match in _DEF.finditer(draft):
        name = match.group(1)
        if name.startswith("test_") or (name.startswith("__") and name.endswith("__")):
            continue
        if name in asked:
            continue
        if len(name) == 1 or name in _OPAQUE:
            return (
                f"opaque name {name}. Use a readable snake_case verb_noun "
                f"(total_price, not calc or tmp)."
            )
        if name != name.lower() or any(ch.isupper() for ch in name):
            return f"functions are snake_case: {name}"
    param = _opaque_param(draft, asked)
    if param:
        return param
    for match in _CLASS.finditer(draft):
        name = match.group(1)
        if name[0].islower() or "_" in name:
            return f"classes are PascalCase: {name}"
    return ""


def refuse_smell_wrong_file(
    task: str,
    action: str,
    path: str,
    located_path: str,
    located_body: str = "",
) -> str:
    if not looks_like_fix_smell(task) or action != "patch" or not located_path:
        return ""
    rel = path.replace("\\", "/").lower()
    located = located_path.replace("\\", "/").lower()
    if "test" not in rel or "test" in located:
        return ""
    old = smell_symbol(task)
    if old and located_body and not re.search(rf"\bdef\s+{re.escape(old)}\b", located_body):
        return ""
    return (
        f"rename the implementation first. "
        f"Action: patch Path: {located_path} Find: the old def line."
    )


def _undefined_message(rel: str, name: str) -> str:
    """Say how to bind the name, not just that it is unbound.

    `Path` used without `from pathlib import Path` was answered with
    "Find: Path Replace: the name you assigned", which asks for a rename
    when the fix is an import line.
    """
    from harness.scan.names import import_for

    line = import_for(name)
    if line:
        return (
            f"{name} is used but never imported. "
            f"Action: patch Path: {rel} Find: {line.split()[-1]} "
            f"Replace: {line.split()[-1]}  # then add at the top: {line}"
        )
    return (
        f"undefined name {name}. "
        f"Action: patch Path: {rel} Find: {name} "
        "Replace: the name you assigned."
    )


def refuse_undefined_draft(task: str, rel: str, original: str, draft: str) -> str:
    """Refuse a write that adds an unbound name, or a bugfix that leaves one."""
    if not draft or not (rel or "").endswith(".py"):
        return ""
    if looks_like_bugfix(task):
        leftover = undefined_names(draft)
        if leftover:
            return _undefined_message(rel, leftover[0])
        return ""
    added = new_undefined(original, draft)
    if added:
        return _undefined_message(rel, added[0]) or (
            f"undefined name {added[0]}. "
            f"Action: patch Path: {rel} Find: {added[0]} "
            "Replace: the name you assigned."
        )
    return ""


def refuse_dropped_definition(task: str, rel: str, original: str, draft: str) -> str:
    """Refuse a write that removes the function the task named.

    Asked to fix the bug in `last_price`, a run rewrote `src/orders.py`
    without it. The file still imported, the suite still passed — there
    was nothing left to fail — and the benchmark reported the function
    missing. One run in five ended that way.

    Deleting the subject is never the fix for "fix the bug in X", so this
    is narrow on purpose: only the one name the task is about, and not
    when the task asks for a rename or a move, where the old name is
    supposed to go.

    It covers what `question_symbol` can name, which is lower case. A
    class called `Ledger` is answered as `ledger` and so is not matched.
    Comparing case-insensitively instead would refuse honest edits to a
    differently-cased name, which is the worse trade.
    """
    symbol = question_symbol(task)
    if not symbol or not rel.endswith(".py"):
        return ""
    # A rename, a move or a removal is entitled to take the name away.
    if any(word in task.lower() for word in ("move ", "rename", "delete", "remove")):
        return ""
    here = rf"(?m)^(?:def|class)\s+{re.escape(symbol)}\b"
    if not re.search(here, original) or re.search(here, draft):
        return ""
    return (
        f"that draft drops {symbol} from {rel}, and the task is about "
        f"{symbol}. Action: patch Path: {rel} Find: a unique line inside "
        f"{symbol} Replace: the corrected line."
    )


def refuse_rename_incomplete(task: str, rel: str, draft: str) -> str:
    """A rename is not done if the old def is still there."""
    if not looks_like_fix_smell(task) or "test" in (rel or "").replace("\\", "/").lower():
        return ""
    old, new = rename_pair(task)
    if not old or not new:
        return ""
    if re.search(rf"^def {re.escape(old)}\b", draft or "", re.MULTILINE):
        return (
            f"still defines {old}. "
            f"Action: patch Find: def {old} Replace: def {new}"
        )
    if not re.search(rf"^def {re.escape(new)}\b", draft or "", re.MULTILINE):
        return (
            f"missing def {new}. "
            f"Action: patch Find: def {old} Replace: def {new}"
        )
    return ""


# Names that say where a thing was put, not what it is. A reader
# grepping for the concern finds nothing, because the file name never
# had one.
DRAWER_STEMS = frozenset(
    {"common", "helper", "helpers", "misc", "shared", "tmp", "util", "utils"}
)


def refuse_opaque_module(rel: str, original: str) -> str:
    """Reject a *new* file whose name names nothing.

    `refuse_opaque_names` reads defs, classes and parameters and never
    looked at the file name, so `pkg/helpers.py` was always allowed —
    and an 8B reaches for it constantly.

    Only a new file. An existing `util.py` in somebody's tree is theirs,
    and refusing to touch it would make the rule about their history
    rather than about this change. Test files are left alone too: a
    `tests/test_util.py` beside a `util.py` is named after the thing it
    tests, which is correct.
    """
    if original.strip():
        return ""
    path = Path(rel)
    if path.name.startswith("test_") or "tests" in path.parts:
        return ""
    stem = path.stem.lower()
    if stem not in DRAWER_STEMS:
        return ""
    return (
        f"opaque module {path.name}. Name the concern it holds "
        "(pricing.py, not helpers.py), so the next reader can find it."
    )
