"""Adding one field to a dict in a long script, issue #159.

Asked `in scripts/bench.py add the field stopped to the dict that run
returns`, three runs failed three ways: the steps ran out with nothing
written, the same refused draft came back, and one said `done` with the
file untouched. Each of those is driven through the loop here with a
scripted model, so a run that ends the same way is told apart from one
that finished.

Driving them showed a fourth, worse than the three: the right patch was
refused too. The layout rule read every `def` in the file as new code,
so any edit to `scripts/bench.py` was "library code in scripts/", and a
file with four functions refused every change to it. The rules about
names, `open()`, `curl` and test functions had the same habit of
blaming a change for what the file already held. However well the model
did, the task could not be finished.
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from harness import Agent, AgentOptions  # noqa: E402
from harness.act.tools import edit_py, patch_py  # noqa: E402
from harness.skillkit.refuse_layout import (  # noqa: E402
    adds_a_definition,
    refuse_layout,
)

TASK = (
    "in scripts/bench.py add the field stopped to the dict that run "
    "returns, taking its value from result.stopped"
)
FIELD = '        "steps": result.steps,'
WITH_STOPPED = FIELD + '\n        "stopped": result.stopped,'


def _bench() -> str:
    """A made-up benchmark script about 300 lines long, `run` in the middle."""
    lines = ['"""A made-up benchmark runner."""', "", ""]
    for number in range(40):
        lines += [
            f"def helper_{number}(x):",
            f'    """Helper number {number}."""',
            f"    return x + {number}",
            "",
            "",
        ]
    lines += [
        "def go(case):",
        "    return case",
        "",
        "",
        "def run(case, model, steps):",
        '    """Run one case and say how it went."""',
        "    result = go(case)",
        "    return {",
        '        "case": case,',
        '        "model": model,',
        '        "ok": result.ok,',
        FIELD,
        "    }",
        "",
    ]
    for number in range(20):
        lines += [f"def tail_{number}():", f"    return {number}", "", ""]
    return "\n".join(lines) + "\n"


def _scripted(*drafts: str):
    """Stand in for the model: hand back these drafts in order."""
    remaining = list(drafts)

    def generate(_prompt: str) -> str:
        return remaining.pop(0) if remaining else "Action: done\nSummary: out of drafts"

    return lambda *a, **k: ("scripted", generate)


class _Run:
    """One whole run on a fresh copy of the made-up project."""

    def __init__(self, drafts, steps: int) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts").mkdir()
            (root / "tests").mkdir()
            bench = root / "scripts" / "bench.py"
            self.before = _bench()
            bench.write_text(self.before, encoding="utf-8")
            with mock.patch("harness.agent.loop.make_generate", _scripted(*drafts)):
                self.result = Agent(
                    AgentOptions(project=root, task=TASK, steps=steps)
                ).run()
            self.after = bench.read_text(encoding="utf-8")

    @property
    def changed(self) -> bool:
        return self.after != self.before


class TheRightPatchLandsTest(unittest.TestCase):
    def test_one_field_added_to_the_dict_finishes_the_run(self) -> None:
        run = _Run(
            [
                f"Action: patch\nPath: scripts/bench.py\nFind: {FIELD}\n"
                f"Replace: {WITH_STOPPED}\n",
                "Action: done\nSummary: added stopped to the dict run returns",
            ],
            steps=4,
        )
        self.assertTrue(run.result.ok, run.result.summary)
        self.assertEqual(run.result.writes, ("scripts/bench.py",))
        self.assertIn('"stopped": result.stopped,', run.after)


class StepsRunOutTest(unittest.TestCase):
    """Failure 1: twenty steps, and the file byte-identical afterwards."""

    def test_the_run_is_not_reported_as_finished(self) -> None:
        run = _Run(["Action: grep\nPattern: stopped"] * 10, steps=5)
        self.assertFalse(run.result.ok)
        self.assertEqual(run.result.stopped, "steps")
        self.assertFalse(run.changed)

    def test_the_repeated_grep_is_answered_with_a_read(self) -> None:
        run = _Run(["Action: grep\nPattern: stopped"] * 10, steps=5)
        refused = [step.refused for step in run.result.steps if step.refused]
        self.assertTrue(refused)
        self.assertIn("Action: read", refused[0])


class RefusedThenRepeatedTest(unittest.TestCase):
    """Failure 2: an Append of `...`, a Find from memory, then the same again."""

    PLACEHOLDER = (
        "Action: patch\nPath: scripts/bench.py\nAppend:\n"
        "def run(case, model, steps):\n    ...\n"
    )
    FROM_MEMORY = (
        "Action: patch\nPath: scripts/bench.py\n"
        "Find: result = run_case(case, model, steps)\n"
        "Replace: result = run_case(case, model, steps)\n"
    )

    def setUp(self) -> None:
        self.run_ = _Run([self.PLACEHOLDER, self.FROM_MEMORY] * 3, steps=6)

    def test_neither_draft_is_written(self) -> None:
        self.assertFalse(self.run_.changed)
        self.assertFalse(self.run_.result.ok)

    def test_each_is_refused_with_its_reason(self) -> None:
        first, second = self.run_.result.steps[:2]
        self.assertIn("run is already defined", first.result)
        self.assertIn("Find: string not in file", second.result)

    def test_the_same_draft_again_is_not_run_again(self) -> None:
        for step in self.run_.result.steps[2:]:
            self.assertIn("already proposed that exact patch", step.refused)

    def test_a_placeholder_inside_the_dict_is_not_written(self) -> None:
        run = _Run(
            [
                f"Action: patch\nPath: scripts/bench.py\nFind: {FIELD}\n"
                f"Replace: {FIELD}\n        ...\n"
            ],
            steps=2,
        )
        self.assertFalse(run.changed)
        self.assertIn("syntax error", run.result.steps[0].result)


class DoneWithNothingChangedTest(unittest.TestCase):
    """Failure 3: `done`, "The line is already correct.", and no field."""

    def test_a_bare_claim_is_reported_as_unfinished(self) -> None:
        run = _Run(["Action: done\nSummary: The line is already correct."] * 4, steps=4)
        self.assertFalse(run.result.ok)
        self.assertFalse(run.changed)
        self.assertIn("unfinished", run.result.summary)

    def test_quoting_a_real_line_without_the_field_is_not_proof(self) -> None:
        run = _Run(
            ["Action: done\nSummary: The line is already correct."]
            + [f"Action: done\nSummary: {FIELD}"] * 3,
            steps=4,
        )
        self.assertFalse(run.result.ok)

    def test_quoting_the_line_it_never_wrote_is_not_proof(self) -> None:
        run = _Run(
            ["Action: done\nSummary: The line is already correct."]
            + ['Action: done\nSummary:         "stopped": result.stopped,'] * 3,
            steps=4,
        )
        self.assertFalse(run.result.ok)


def _module(*, tail: str = "", before: str = "") -> str:
    return (
        before
        + "".join(f"def fn_{n}():\n    return {n}\n\n\n" for n in range(5))
        + 'def run():\n    return {\n        "a": 1,\n    }\n'
        + tail
    )


class _Project:
    def __init__(self, rel: str, text: str) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.path = self.root / rel
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(text, encoding="utf-8")
        self.rel = rel

    def add_field(self) -> str:
        return patch_py(
            self.root,
            self.rel,
            '        "a": 1,',
            '        "a": 1,\n        "stopped": 2,',
            task=f"in {self.rel} add the field stopped to the dict run returns",
        )

    def close(self) -> None:
        self._tmp.cleanup()


class AChangeIsJudgedOnWhatItAddsTest(unittest.TestCase):
    """What the file already held is not this change's to answer for."""

    def _assert_lands(self, rel: str, text: str) -> None:
        project = _Project(rel, text)
        self.addCleanup(project.close)
        got = project.add_field()
        self.assertTrue(got.startswith("patched"), got)
        self.assertIn('"stopped": 2,', project.path.read_text(encoding="utf-8"))

    def test_a_script_with_no_main(self) -> None:
        self._assert_lands("scripts/bench.py", _module())

    def test_a_script_with_a_main(self) -> None:
        self._assert_lands("scripts/cli.py", _module(tail="\n\ndef main():\n    run()\n"))

    def test_a_module_with_many_functions(self) -> None:
        self._assert_lands("pkg/many.py", _module())

    def test_a_file_that_already_has_an_opaque_parameter(self) -> None:
        self._assert_lands("pkg/bench.py", _module(before="def helper(x):\n    return x\n\n\n"))

    def test_a_file_that_already_opens_a_file(self) -> None:
        self._assert_lands(
            "pkg/bench.py",
            _module(before="def load(path):\n    return open(path).read()\n\n\n"),
        )

    def test_a_file_that_already_has_a_test_function(self) -> None:
        self._assert_lands(
            "pkg/bench.py", _module(before="def test_thing():\n    assert run()\n\n\n")
        )

    def test_a_file_that_already_shells_out(self) -> None:
        self._assert_lands(
            "pkg/bench.py",
            _module(before="import os\nCLEAR = os.system('clear')\n\n\n"),
        )


class NewCodeIsStillJudgedTest(unittest.TestCase):
    """The same rules still refuse what a change brings in."""

    def _refusal(self, rel: str, append: str) -> str:
        project = _Project(rel, _module())
        self.addCleanup(project.close)
        got = patch_py(project.root, rel, "", "", append=append, task="tidy the module")
        self.assertEqual(project.path.read_text(encoding="utf-8"), _module())
        return got

    def test_a_new_function_in_a_script_without_main(self) -> None:
        got = self._refusal("scripts/bench.py", "def extra():\n    return 1\n")
        self.assertIn("library code is not in scripts/", got)

    def test_a_new_function_in_a_module_with_many(self) -> None:
        got = self._refusal("pkg/many.py", "def extra():\n    return 1\n")
        self.assertIn("already has 6 functions", got)

    def test_a_new_opaque_parameter(self) -> None:
        project = _Project("pkg/one.py", 'def run():\n    return {\n        "a": 1,\n    }\n')
        self.addCleanup(project.close)
        got = patch_py(
            project.root, "pkg/one.py", "", "",
            append="def scale(x):\n    return x * 2\n", task="tidy the module",
        )
        self.assertIn("opaque parameter x", got)

    def test_a_new_test_function_in_the_implementation(self) -> None:
        project = _Project("pkg/one.py", 'def run():\n    return {\n        "a": 1,\n    }\n')
        self.addCleanup(project.close)
        got = patch_py(
            project.root, "pkg/one.py", '        "a": 1,',
            '        "a": 1,\n    }\n\n\ndef test_run():\n    assert run()\n    return {',
            task="tidy the module",
        )
        self.assertIn("tests go in tests/", got)


class AddsADefinitionTest(unittest.TestCase):
    def test_a_changed_body_adds_none(self) -> None:
        original = "def run():\n    return 1\n"
        self.assertFalse(adds_a_definition(original, "def run():\n    return 2\n"))

    def test_a_new_name_adds_one(self) -> None:
        original = "def run():\n    return 1\n"
        self.assertTrue(
            adds_a_definition(original, original + "\n\ndef extra():\n    return 2\n")
        )

    def test_a_draft_of_only_the_new_function_adds_one(self) -> None:
        """`edit` may send just the addition, not the whole file."""
        self.assertTrue(adds_a_definition("def run():\n    pass\n", "class Extra:\n    pass\n"))

    def test_a_method_is_not_top_level(self) -> None:
        original = "class Box:\n    pass\n"
        self.assertFalse(
            adds_a_definition(original, "class Box:\n    def size(self):\n        return 1\n")
        )

    def test_the_layout_rule_lets_an_edit_through(self) -> None:
        self.assertEqual(refuse_layout("scripts/bench.py", _module(), _module(tail="\n")), "")

    def test_edit_still_refuses_a_new_function_in_a_long_module(self) -> None:
        project = _Project("pkg/many.py", _module())
        self.addCleanup(project.close)
        got = edit_py(project.root, "pkg/many.py", "def extra():\n    return 1\n")
        self.assertIn("already has 6 functions", got)


if __name__ == "__main__":
    unittest.main()
