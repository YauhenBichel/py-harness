"""Whether a change runs the same on every machine and is safe to ship.

Shell fetches where urllib would do, operations files that pipe a
download into a shell, bind every address or inline a secret, and paths
that only work on one platform. `CHANGE_RULES` in `act/gate.py` runs
them in order.
"""

from __future__ import annotations

import re
from pathlib import Path


_SHELL_FETCH = re.compile(
    r"(?m)^\s*(os\.system|subprocess\.|Popen)|"
    r"\b(curl|wget)\s+\S"
)


def refuse_shell_fetch(rel: str, draft: str) -> str:
    """HTTP helpers use urllib. curl|sh is already PV003; this catches curl alone.

    Test files may quote the blocked pattern, so they are not judged.
    """
    if "test" in rel.replace("\\", "/").lower():
        return ""
    if not draft or not _SHELL_FETCH.search(draft):
        return ""
    return "urllib.request only. Do not emit curl, wget, or os.system."


_PIPE_SH = re.compile(r"curl\s+\S+.*\|\s*(sh|bash)|wget\s+\S+.*\|\s*(sh|bash)", re.I)


_BIND_ALL = re.compile(r"0\.0\.0\.0")


_INLINE_SECRET = re.compile(
    r"""(?i)(api[_-]?key|token|password|secret)\s*[:=]\s*['"][^'"]{8,}['"]"""
)


def refuse_ops_draft(rel: str, draft: str) -> str:
    """Workflow YAML stays a test runner. No installer pipe, no public bind."""
    suffix = Path(rel or "").suffix.lower()
    if suffix not in {".yml", ".yaml"} and "workflow" not in (rel or "").lower():
        return ""
    if not draft:
        return ""
    if _PIPE_SH.search(draft):
        return "no curl|sh in a workflow. Run unittest only."
    if _BIND_ALL.search(draft):
        return "do not bind 0.0.0.0. Keep the sidecar on 127.0.0.1."
    if _INLINE_SECRET.search(draft):
        return "no inline secrets. Use the runner's secret store, or omit."
    return ""


_OS_PATH = re.compile(
    r"\bos\.path\.(join|exists|isfile|isdir|dirname|abspath|basename|"
    r"expanduser|normpath)\b"
)


_HARD_HOME = re.compile(
    r"""['"](?:/Users/|/home/|[A-Za-z]:\\Users\\|[A-Za-z]:\\\\Users\\\\)"""
)


_HARD_TMP = re.compile(r"""['"]/tmp/""")


_POSIX_ONLY_VENV = re.compile(r"""['"]bin/python['"]""")


_OPEN_CALL = re.compile(r"\bopen\(([^)]*)\)")


def refuse_platform_draft(rel: str, draft: str) -> str:
    """Path helpers stay pathlib and work on Windows, macOS, and Linux.

    Test files may quote a blocked pattern, so they are not judged.
    """
    if "test" in (rel or "").replace("\\", "/").lower():
        return ""
    if not draft:
        return ""
    if _OS_PATH.search(draft):
        return (
            "use pathlib. Path / 'src' / 'app.py', not os.path.join. "
            "exists is Path.exists()."
        )
    if _HARD_HOME.search(draft):
        return "no hardcoded home. Use Path.home()."
    if _HARD_TMP.search(draft):
        return "no hardcoded /tmp. Use tempfile.TemporaryDirectory."
    if _POSIX_ONLY_VENV.search(draft) and "Scripts" not in draft:
        return (
            "venv interpreter is Scripts/python.exe on Windows, "
            "bin/python on POSIX. Branch on os.name."
        )
    for match in _OPEN_CALL.finditer(draft):
        args = match.group(1)
        if "encoding" in args:
            continue
        if re.search(r"['\"][^'\"]*b", args):
            continue
        return 'open(..., encoding="utf-8"). Text files need an encoding.'
    if ".chmod(" in draft and "nt" not in draft:
        return 'chmod is POSIX-only. Guard with os.name != "nt".'
    return ""
