# Changelog

Notable changes to py-harness. Newest first. Each release section lists
what changed for someone using the harness, with the issue it closes.

## Unreleased

### Added

- `scripts/measure/probe_names.py` measures whether the 8B's first turn
  still adds `def calc` or `(x, y)` and whether `refuse_opaque_names`
  catches it, judging only the added lines as the gate does. Nine runs on
  `llama3.1:8b`: `calc` only when the task asked for it, no unasked opaque
  name. Rows in `docs/experiments/def-calc.json`; notes in
  [Small models, classic development](docs/investigations/small-llm-harness.md).
  `skill_probe` gains a per-call timeout, explicit skills and temporary
  skill overrides. ([#101](https://github.com/YauhenBichel/py-harness/issues/101))
- `scripts/measure/probe_skills.py` builds the first Action matrix for
  every kit skill: one task each, the skill loaded alone, three runs, and
  an offline check that the picker would load it. On `llama3.1:8b` 6 of 24
  skills keep their intended first Action; six more draft `patch` where
  the skill says `edit`. Rows in `docs/experiments/first-action-matrix.json`;
  notes in [Everyday skills](docs/investigations/everyday-skills.md).
  ([#89](https://github.com/YauhenBichel/py-harness/issues/89))
- `scripts/measure/probe_algorithm.py` compares the shipped
  `write-algorithm` skill with a generic one (stub, no baked binary
  search) on a search and a stack task. On `llama3.1:8b` the generic skill
  parsed 6 / 6 against 5 / 6, but two of three stacks still went to
  `pkg/index_of.py`, the default path `task.py` puts in the brief. Rows in
  `docs/experiments/generic-algorithm.json`; notes in
  [Everyday skills](docs/investigations/everyday-skills.md).
  ([#90](https://github.com/YauhenBichel/py-harness/issues/90))
- `scripts/measure/probe_models.py` runs the same first-turn probe for
  two models and tables the intended first Action and file per task.
  `qwen2.5-coder:7b` scored 4 / 15 against `llama3.1:8b`'s 10 / 15; it
  mostly answered in Markdown with no `Action:` line, so the default stays
  the 8B. Rows in `docs/experiments/qwen-vs-llama.json`; notes in
  [Hub models](docs/investigations/hub-models.md).
  ([#91](https://github.com/YauhenBichel/py-harness/issues/91))

### Changed

- The rules that judge a proposed change now live in four modules, one
  per question: `skillkit/refuse_names.py` (opaque names, undefined or
  dropped definitions, half-done renames), `skillkit/refuse_layout.py`
  (which file the code belongs in), `skillkit/refuse_platform.py` (shell
  fetches, operations files, platform paths) and
  `skillkit/refuse_change.py` (test and stub rules). Rules that judge
  whether a run may finish stay in `skillkit/refuse_finish.py`. No rule
  or message changed. The unused alias `refuse_package_done` is gone;
  call `refuse_write_done`. ([#98](https://github.com/YauhenBichel/py-harness/issues/98))

### Fixed

- A small edit to an existing file is no longer refused for code the
  file already held. The layout rule refused every change to a
  `scripts/` file without `main` and to any module with four or more
  functions, so adding one field to a dict could not land. It now fires
  only when the change adds a new top-level function or class. The rules
  for opaque names, `open()` encodings, shell fetches, platform paths,
  workflow YAML and test functions in implementation files now judge
  only the lines a change adds. ([#159](https://github.com/YauhenBichel/py-harness/issues/159))
- A "write tests" run no longer says `done` before the suite has run
  green: the tests must be collected and pass after the last write.
  A test file that does not import, or whose assertion fails, is sent
  back to `run`. ([#173](https://github.com/YauhenBichel/py-harness/issues/173))
