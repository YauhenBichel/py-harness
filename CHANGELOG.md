# Changelog

Notable changes to py-harness. Newest first. Each release section lists
what changed for someone using the harness, with the issue it closes.

## Unreleased

### Fixed

- A "write tests" run no longer says `done` before the suite has run
  green: the tests must be collected and pass after the last write.
  A test file that does not import, or whose assertion fails, is sent
  back to `run`. ([#173](https://github.com/YauhenBichel/py-harness/issues/173))
