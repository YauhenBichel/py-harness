"""Whether one proposed change may be written.

Each rule reads a draft and answers with a refusal or nothing. They
are run in order by `CHANGE_RULES` in `act/gate.py`, and each was
written from a run that went wrong: a module shadowing the standard
library, a function whose body was `...`, a test asserting nothing.
"""

from __future__ import annotations

import ast
import re

from harness.task import (
    looks_like_add_feature,
    looks_like_everyday_code,
    question_symbol,
)


_TASK_SIGNATURE = re.compile(r"\b\w+\s*\(\s*([^)]*?)\s*\)")


_ABOUT_FILES = re.compile(
    r"\b(file|files|path|paths|read|reads|load|loads|parse|parses|"
    r"open|opens|contents|lines of|\.env|config|json|csv|yaml|toml)\b",
    re.I,
)


def task_names_arguments(task: str) -> str:
    """The argument list the task itself gives, or ""."""
    symbol = question_symbol(task)
    if not symbol:
        return ""
    found = re.search(rf"\b{re.escape(symbol)}\s*\(\s*([^)]*?)\s*\)", task)
    return found.group(1).strip() if found else ""


def refuse_add_opens_file(task: str, rel: str, draft: str) -> str:
    """Counting the prices of an order does not mean opening a file.

    A live 8B read `add a function total_lines` in an orders module as a
    file-line counter and appended `open(file_path)`.

    The first version of this refused `open(` in any added function and
    told the model to write `return len(prices)` instead. That is only
    right for the one task it was written for. `read_env_file(path)` has
    to open a file — refusing it left a function returning an int where
    the caller wanted a dict, and the run spent its whole budget being
    told to write something else. So this now declines to judge whenever
    the task itself mentions files, or names its own arguments.
    """
    if not looks_like_add_feature(task):
        return ""
    if "test" in (rel or "").replace("\\", "/").lower():
        return ""
    if not draft or not re.search(r"\bopen\s*\(", draft):
        return ""
    if _ABOUT_FILES.search(task):
        return ""
    if task_names_arguments(task):
        return ""
    symbol = question_symbol(task) or "the_new_function"
    return (
        f"Reading a file is not what {symbol} was asked for. "
        f"Action: patch Path: {rel} Append: def {symbol}(...) using the "
        "values the module already has."
    )


def refuse_stub_body(task: str, rel: str, draft: str) -> str:
    """Refuse a requested function whose body is `...` or `pass`.

    Asked to create `slugify`, a live 8B wrote

        def slugify(text: str) -> str: ...

    twice. It parses, it passes a name check, and it does nothing. A
    stub is a reasonable thing to write when someone asked for an
    interface; it is not what "create a function that lowercases and
    joins words" asked for.

    Every function in the draft is judged, not only the one the task
    names. The task wording does not reliably yield that name — for
    "create a function slugify(text)" it comes back as "create" — and on
    an add-feature task an empty body is wrong whatever it is called.
    """
    if "test" in (rel or "").replace("\\", "/").lower():
        return ""
    if not (looks_like_add_feature(task) or looks_like_everyday_code(task)):
        return ""
    try:
        tree = ast.parse(draft or "")
    except (SyntaxError, ValueError):
        return ""
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        body = [
            item
            for item in node.body
            if not (
                isinstance(item, ast.Expr)
                and isinstance(item.value, ast.Constant)
                and isinstance(item.value.value, str)
            )
        ]
        empty = all(
            isinstance(item, ast.Pass)
            or (
                isinstance(item, ast.Expr)
                and isinstance(item.value, ast.Constant)
                and item.value.value is Ellipsis
            )
            for item in body
        )
        if body and empty:
            return (
                f"def {node.name} has no body. Write what it does, not a "
                f"placeholder. Action: patch Path: {rel} Append: def "
                f"{node.name}(...) with a return statement."
            )
    return ""


_TEST_DEF = re.compile(r"^[ \t]*def\s+(test_\w+)\s*\(", re.MULTILINE)


_TEST_CLASS = re.compile(r"^[ \t]*class\s+(\w+)\s*\(", re.MULTILINE)


_ONE_SHOT_ASSERT = re.compile(
    r"self\.assert\w+\s*\(\s*[A-Za-z_]\w+\s*\(",
)


_OPAQUE_TEST_PART = frozenset(
    {"bar", "foo", "fn", "func", "it", "ok", "tmp", "works"}
)


_ACT_NAMES = ("got", "actual", "result", "outcome")


def refuse_weak_test(rel: str, draft: str) -> str:
    """Refuse a newly written test that is unclear about what it checks.

    Calibrated against this project's own tests: none of them is refused.
    A rule that rejects the code it is shipped with is not a style rule, it
    is an obstacle, so `tests/test_refusals.py` checks that directly.

    Only a draft holding a single test is judged on arrangement. A whole
    file holds many tests written over time, and judging it as one unit
    turns one inline assertion anywhere into a refusal for everything.
    """
    posix = rel.replace("\\", "/").lower()
    if "test" not in posix and "def test_" not in (draft or ""):
        return ""
    if "def test_" not in (draft or ""):
        return ""
    one_test = len(_TEST_DEF.findall(draft)) == 1
    for match in _TEST_CLASS.finditer(draft):
        name = match.group(1)
        if name.startswith("test_") or name in {"Test", "Tests"} or "_" in name:
            return (
                f"class name {name}. Use Test<Unit> PascalCase "
                "(TestMultiply), not Tests or test_mathy."
            )
    for match in _TEST_DEF.finditer(draft):
        name = match.group(1)
        parts = name.split("_")
        # A short name is only a problem when it says nothing: test_total
        # and test_health name their subject, test_ok and test_works do not.
        # An opaque word only makes a name opaque when it carries the
        # meaning. test_it_works says nothing;
        # test_the_suite_passes_before_the_agent_touches_it says plenty and
        # happens to end in "it".
        if len(parts) <= 3 and any(part in _OPAQUE_TEST_PART for part in parts[1:]):
            return (
                f"opaque test name {name}. "
                "Name the behavior, not it/fn/ok/works."
            )
    # Anchored to the start of a line so the phrase inside a string literal,
    # which is how several of this project's own tests carry sample code,
    # is not mistaken for the statement.
    if re.search(r"^[ \t]*assert\s+True\b", draft, re.MULTILINE):
        return "do not assert True. Assert the value you computed."
    named_act = any(re.search(rf"\b{name}\s*=", draft) for name in _ACT_NAMES)
    if one_test and _ONE_SHOT_ASSERT.search(draft) and not named_act:
        return (
            "use AAA. Arrange inputs, Act: got = multiply(left, right), "
            "Assert: self.assertEqual(got, expected)."
        )
    return ""


def refuse_test_in_impl(rel: str, draft: str) -> str:
    """Tests belong in tests/. Live 8B wrote def test_ into src/orders.py."""
    posix = (rel or "").replace("\\", "/").lower()
    if "test" in posix or posix.endswith("conftest.py"):
        return ""
    if re.search(r"^[ \t]*def test_", draft or "", re.MULTILINE):
        return (
            "tests go in tests/test_<unit>.py. "
            "Do not write def test_ in the implementation file."
        )
    return ""


_SELF_AT_TOP = re.compile(r"^def\s+(\w+)\s*\(\s*(self|cls)\b", re.MULTILINE)


def refuse_self_at_module_level(rel: str, draft: str) -> str:
    """Refuse a def at column 0 whose first parameter is self or cls.

    A class method emitted with no class around it. Live 8B wrote
    `def total_lines(self) -> int` at module level, which nothing can
    call, and `def test_apply_discount(self)` with no TestCase, which
    discovery never collects. Issues #173 and #174 are the same shape
    twice; this is the one check both asked for.
    """
    match = _SELF_AT_TOP.search(draft or "")
    if not match:
        return ""
    name, first = match.group(1), match.group(2)
    posix = (rel or "").replace("\\", "/").lower()
    if name.startswith("test_") or "test" in posix:
        return (
            f"def {name}({first}, ...) is at module level with no class around it, "
            "so unittest never collects it. Put it, indented, inside "
            "`class Test...(unittest.TestCase):`."
        )
    return (
        f"def {name}({first}, ...) is at module level with no class around it, "
        f"so nothing can call it. Write def {name}(...) without `{first}`, "
        "taking what it needs as arguments."
    )


def wrap_bare_unittest(source: str, symbol: str) -> str:
    """8B writes def test_*(self) with no TestCase. Wrap it."""
    if "TestCase" in source:
        return source
    if not re.search(r"^def\s+test_\w+\s*\(\s*self", source, re.MULTILINE):
        return source
    class_name = "Test" + "".join(
        part[:1].upper() + part[1:] for part in symbol.split("_") if part
    )
    if class_name == "Test":
        class_name = "TestModule"
    import_line = f"from pkg.{symbol} import {symbol}\n\n" if symbol else ""
    body = "\n".join(
        ("    " + line if line.strip() else "") for line in source.strip().splitlines()
    )
    return (
        "import unittest\n\n"
        f"{import_line}"
        f"class {class_name}(unittest.TestCase):\n"
        f"{body}\n\n"
        'if __name__ == "__main__":\n'
        "    unittest.main()\n"
    )
