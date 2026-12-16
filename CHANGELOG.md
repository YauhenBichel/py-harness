# Changelog

Notable changes to py-harness. Newest first. Each release section lists
what changed for someone using the harness, with the issue it closes.

## Unreleased

### Fixed

- A small edit to an existing file is no longer refused for code the
  file already held. The layout rule refused every change to a
  `scripts/` file without `main` and to any module with four or more
  functions, so adding one field to a dict could not land. It now fires
  only when the change adds a new top-level function or class. The rules
  for opaque names, `open()` encodings, shell fetches, platform paths,
  workflow YAML and test functions in implementation files now judge
  only the lines a change adds. ([#159](https://github.com/YauhenBichel/py-harness/issues/159))
