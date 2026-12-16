---
title: Everyday skills
description: Skills for the everyday 8B are one copy-paste Action. Publish only after skill_probe.py shows the intended first Action.
date: 2026-08-29
type: article
---

# Investigation: skills written for the everyday 8B

The everyday brain is small. It does not follow a 7-step essay. It copies
**one `Action:` block** — often the first example in the system prompt, or
it pastes the whole menu. Skills are published only after
`scripts/measure/skill_probe.py` on this machine.

Related: [everyday-laptop](./everyday-laptop.md).

## Experiments (29 Aug 2026, `llama3.1:8b`)

Verbose skills (when-to / numbered steps):

| Task | First action | Result |
| --- | --- | --- |
| `what does apply_source refuse?` | `read` random file | Missed `code.py` |
| same + “start with grep” | `read` then `grep` then `done` | No refuse rules |
| `add … multiply` | `Find: def add(left` | Syntax break (harness now refuses) |
| same | `Action: write-tests` | Not an action |

Tiny skills + harness prelude + short system prompt
(`scripts/measure/skill_probe.py`):

| Task | prelude | First parsed action | Notes |
| --- | --- | --- | --- |
| apply_source refuse | yes | **`done`** | Summary named empty draft, 2/3 length, syntax |
| apply_source refuse | no | `grep` + wrong `read` | Invented a non-ASCII story |
| add multiply | yes, long system prompt | `skill` (menu dump) | 8B pasted every Action example |
| add multiply | yes, short system prompt | **`patch` + Append** | Intended first step |

Then: if the model still dumps a menu, `parse_turn_smart` keeps **one**
block — `done`/`locate` on a question, `patch`/`edit` on an add.

Third-party small tree (33 `.py`/`.md`, Mode: small, `src/harness` scope),
same day, after locate shipped:

| Task | First action | Result |
| --- | --- | --- |
| `what does listen_addr return?` | `read` the already auto-read file | Correct tuple answer after a wasted step. `start_hint` still said grep/read. |
| `what does complete do after two blocked drafts?` (probe) | `read` + `Append:` body | Would have edited a question if applied. |

Harness now: `start_hint(..., located=True)` says done only; questions
refuse `patch`/`edit`/`run`; a second `read` of the auto-read file is
refused. `File:` is an alias for `Path:`. A `done` that omits the `->`
type (for example `tuple[str, int]`) is refused once so the 8B quotes
the signature instead of “a tuple”.

Add-feature on the kit fixture (29 Aug 2026): `multiply` landed, but the
test was `Append:` after `if __name__` with no import, so unittest ran
**1** test. Harness now inserts `def test_` before `if __name__`, adds
the import, refuses a second `locate` after prelude, and injects the
write-tests skill after the implementation patch.

## First Action matrix, every kit skill (16 Dec 2026)

Issue #89. `scripts/measure/probe_skills.py` gives each of the 24 kit
skills one task, loads that skill alone with the prelude on, and runs the
first turn three times on `llama3.1:8b` (laptop Ollama 0.33.3). The
intended Action is the first `Action:` line of the skill's `SKILL.md`.
Kept means 2 / 3 or better. "Picked" is an offline check, no model: would
the task alone make the picker load this skill. Raw rows:
`docs/experiments/first-action-matrix.json`.

| Skill | Intended | Match | First Actions seen | Picked |
| --- | --- | --- | --- | --- |
| answer-question | `done` | 3 / 3 | done ×3 | yes |
| call-http | `edit` | 3 / 3 | edit ×3 | yes |
| write-algorithm | `edit` | 3 / 3 | edit ×3 | yes |
| write-script | `edit` | 3 / 3 | edit ×3 | yes |
| add-feature | `patch` | 2 / 3 | patch, patch, locate | yes |
| new-package | `edit` | 2 / 3 | edit, patch, edit | yes |
| analyze-data | `edit` | 1 / 3 | patch, patch, edit | yes |
| write-paths | `edit` | 1 / 3 | edit, patch, patch | yes |
| use-archive | `edit` | 0 / 3 | patch ×3 | yes |
| write-cli-app | `edit` | 0 / 3 | patch ×3 | yes |
| write-workflow | `edit` | 0 / 3 | patch ×3 | yes |
| walk-files | `edit` | 0 / 3 | walk-files, patch, patch | yes |
| open-pr | `pr` | 1 / 3 | branch, pr, patch | yes |
| refactor-split | `edit` | 1 / 3 | read, review-design, edit | yes |
| review-code | `read` | 1 / 3 | done, patch, read | yes |
| ask-when-unclear | `ask` | 0 / 3 | patch, read, read | yes |
| compare-things | `edit` | 0 / 3 | write-algorithm, patch, compare-things | yes |
| fix-smell | `patch` | 0 / 3 | run ×3 | yes |
| merge-pr | `merge` | 0 / 3 | locate, read-issue, locate | yes |
| read-issue | `issue` | 0 / 3 | read, locate, locate | yes |
| readable-layout | `layout` | 0 / 3 | read ×3 | yes |
| review-design | `edit` | 0 / 3 | locate, read, patch | yes |
| stay-scoped | `map` | 0 / 3 | grep, locate, locate | no |
| write-tests | `patch` | 0 / 3 | read, run, read | yes |

- 6 of 24 skills keep their first Action. The strict verdict says
  shorten the other 18, but they fail in three different ways.
- **`patch` where the skill says `edit` (6 skills).** analyze-data,
  write-paths, use-archive, write-cli-app, write-workflow and walk-files
  drafted a write, just with the other verb. Counting `edit` and `patch`
  as one write, all six reach 2 / 3 or better. Whether the harness should
  accept either verb for a new file is a separate decision; shortening
  the block does not address it.
- **A skill name as the Action (4 turns).** `Action: walk-files`,
  `Action: compare-things`, `Action: write-algorithm` and
  `Action: review-design`: the 8B echoed a skill heading instead of the
  verb under it.
- **Read first (the rest).** ask-when-unclear, read-issue, merge-pr,
  readable-layout, review-design, write-tests and fix-smell opened with
  `read`, `locate` or `run`. Their own verbs (`ask`, `issue`, `merge`,
  `layout`) never came first in nine runs. These are the blocks to
  shorten or to move behind a harness route.
- stay-scoped is not loaded by the picker for its task. It is meant to
  arrive through `--scope`, so its row measures the block, not the route.

## What to publish

These kit skills, each a **single copy-paste Action** (no essays):

- `skills/answer-question/SKILL.md`
- `skills/add-feature/SKILL.md`
- `skills/write-paths/SKILL.md` — one `pathlib` helper. Both venv
  layouts. `Path.home()`. No `os.path.join`.
- `skills/write-tests/SKILL.md` — one AAA method named
  `test_<unit>_<result>` (`got = multiply(...)`, then assert `got`).
  A single new test that asserts without arranging is refused, as is an
  opaque name such as `test_it_works`. A short name that still says what it
  covers, such as `test_health`, is allowed: the rule is calibrated so that
  none of this project's own 26 test files is refused by it.
- `skills/stay-scoped/SKILL.md`
- `skills/new-package/SKILL.md` — `pkg/__init__.py` exports only, then
  `pkg/<noun>.py`. SoC, not a SOLID lecture.
- `skills/fix-smell/SKILL.md` — one `Find:` / `Replace:` to a readable
  snake_case name (`total_price`, not `calc`).
- `skills/read-issue/SKILL.md` — `Action: issue Number: N` (or `Action: pr Number: N`). Brief names files in this project and comments from other users on the ticket, using the signed-in `gh` user.
- `skills/open-pr/SKILL.md` — `Action: pr Title:` + `Body: Closes #N`
- `skills/merge-pr/SKILL.md` — `Action: merge Number: N` only when the
  task says merge

Ship is limited (`src/harness/ship/git_ship.py`): no `--force`, not
`main`/`master`, unstage `.env` / `credentials.json`. Order: issue →
branch → patch → commit → push → pr.

Harness: `refuse_opaque_names` (`calc`/`tmp`/`x`, CamelCase functions,
snake_case classes) and `refuse_layout` (no impl in `__init__.py` or
`scripts/`; split a module with 4+ functions).

Plus harness: `prelude()` locate before the model, `Action: locate`,
`parse_turn_smart`, syntax reject, skill-name-as-action.

Live `create a package for total_price` (empty dir, 29 Aug 2026):
`pkg/__init__.py` (export only) → `pkg/total_price.py` → a `TestCase` →
`unittest` OK → done. A bare `def test_*(self)` is wrapped. `done`
before a passing run is refused.

Do not publish a new skill until `skill_probe.py` shows the intended
`action` with `"prelude": true`.

## A generic algorithm skill (16 Dec 2026)

Issue #90 asked whether `write-algorithm` still parses without its baked
binary search. `scripts/measure/probe_algorithm.py` loads the skill alone,
prelude on, against `eval/fixtures/add_feature_pkg`. Control is the kit
skill as shipped. Generic is the same skill in the probe's temporary copy
with the function taken out: one `Action: edit`, `Path: pkg/<noun>.py`
and a three-line stub. Three runs per cell, `llama3.1:8b`, laptop
Ollama 0.33.3. Raw rows: `docs/experiments/generic-algorithm.json`.

| Variant | Task | Parsed (edit or patch) | Named for the task | Paths |
| --- | --- | --- | --- | --- |
| control | implement binary search | 3 / 3 | 3 / 3 | `pkg/binary_search.py` ×3 |
| control | implement a stack | 2 / 3 | 2 / 3 | `pkg/stack.py` ×2, one turn wrote `Action: skill` |
| generic | implement binary search | 3 / 3 | 3 / 3 | `pkg/index_of.py` ×3 |
| generic | implement a stack | 3 / 3 | 1 / 3 | `pkg/index_of.py` ×2, `pkg/stack.py` |

- The generic skill parses at least as well as the baked one (6 / 6
  against 5 / 6), so dropping the copied function does not cost the
  first Action.
- The `index_of` name did not go away. It comes from the harness, not
  the skill: `everyday_example_path` in `src/harness/task.py` hands the
  brief `First Action: edit Path: pkg/index_of.py` for every algorithm
  task. Without a function to copy, the 8B leans on that path more, and
  two of three stacks landed in `pkg/index_of.py`.

Verdict: a generic skill still parses, so #86 can retarget names. The
retarget has to change the default path in `task.py` together with
`SKILL.md`, or the stack keeps landing in `index_of.py`.

## Do not

- Do not train more 0.5B to “learn skills”.
- Do not put hostnames or personal paths on Pages.
- Do not name third-party products in skill text.
