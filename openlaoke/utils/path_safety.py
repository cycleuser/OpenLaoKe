"""Shared path resolution and validation for file-operating tools.

All tools that touch the filesystem should use these helpers to ensure
consistent workspace-containment checks. Previously each tool copy-pasted
its own version of this logic, leading to inconsistencies (e.g. Glob/Grep
skipped validation entirely).
"""

from __future__ import annotations

import os


def _clean(path: str) -> str:
    """Replace characters a filesystem cannot hold with U+FFFD.

    JSON strings may contain lone surrogates (``"\\ud800"``), and a model does
    emit them when it echoes a broken escape. ``os.path`` then raises
    ``UnicodeEncodeError`` out of a path helper, which surfaces to the user as an
    encoding error instead of "no such file". Replacing the character keeps the
    rest of the check, the containment test included, working normally.
    """
    try:
        path.encode("utf-8")
    except UnicodeEncodeError:
        return path.encode("utf-8", "surrogatepass").decode("utf-8", "replace")
    return path


def resolve_path(path: str, cwd: str) -> str:
    """Resolve a path relative to cwd, normalising it.

    ``~`` is expanded first: a model that writes ``~/.openlaoke/config.json``
    means the home directory, not a directory called ``~`` inside the working
    directory, and joining it onto the cwd pointed every tool at the wrong file.
    """
    path = _clean(path)
    if path.startswith("~"):
        path = os.path.expanduser(path)
    if os.path.isabs(path):
        return os.path.normpath(path)
    return os.path.normpath(os.path.join(cwd, path))


def validate_path(resolved: str, cwd: str) -> str | None:
    """Return an error message if *resolved* is outside the workspace or
    user home directory, else ``None``.

    Allows paths under the current working directory or the user's home
    directory. This matches Claude Code / opencode containment semantics.
    """
    resolved = _clean(resolved)
    real_resolved = os.path.realpath(resolved)
    real_cwd = os.path.realpath(cwd)
    home = os.path.realpath(os.path.expanduser("~"))

    if _contains(real_cwd, real_resolved) or _contains(home, real_resolved):
        return None
    if _is_user_home_path(resolved):
        return None
    return f"Path '{resolved}' is outside workspace and home directory"


def validate_path_strict(resolved: str, cwd: str) -> str | None:
    """Workspace-only containment for multi-file writers (apply_patch).

    :func:`validate_path` allows ``$HOME`` because some agent flows legitimately
    touch ``~/.openlaoke`` and friends. A patch tool accepts a whole tree of
    paths in a single call, so it deserves tighter confinement than a
    one-file ``Write``; otherwise a stray ``*** Add File: ../../evil``
    silently scatters files across the user's home. Callers that truly want
    to write outside the project can use ``Write`` or ``Bash`` instead.
    """
    resolved = _clean(resolved)
    real_resolved = os.path.realpath(resolved)
    real_cwd = os.path.realpath(cwd)
    if _contains(real_cwd, real_resolved):
        return None
    return f"Path '{resolved}' is outside the workspace"


def _contains(parent: str, child: str) -> bool:
    """Check if *child* path is inside *parent*."""
    try:
        rel = os.path.relpath(child, parent)
        return not rel.startswith("..")
    except ValueError:
        return False


def _is_user_home_path(path: str) -> bool:
    """Check if path is under user home directory, allowing truncated usernames."""
    home = os.path.realpath(os.path.expanduser("~"))
    home_parent = os.path.dirname(home)
    if path.startswith(home_parent + "/"):
        parts = path[len(home_parent) + 1 :].split("/", 1)
        if parts and os.path.basename(home).startswith(parts[0]):
            return True
    return False


_SYSTEM_READ_PREFIXES = (
    "/proc",
    "/sys",
    "/etc",
    "/var",
    "/usr",
    "/opt",
    "/tmp",
    "/dev",
    "/Library",
    "/Applications",
    "/System",
    "/Volumes",
    "/private/etc",
    "/private/var",
    "/private/tmp",
)


_SENSITIVE_HOME_PATHS = (
    ".ssh",
    ".aws",
    ".gnupg",
    ".netrc",
    ".kube",
    ".docker/config.json",
    ".config/gh",
    ".config/gcloud",
    ".config/hub",
)


def _is_sensitive_home_path(real: str) -> bool:
    """Credential stores under ``$HOME`` that a read tool should not open.

    ``$HOME`` itself is readable — the agent legitimately inspects
    ``~/.openlaoke`` — but keys and cloud tokens are a different matter: a
    directory listing of them is harmless, their contents are not, and a model
    that greps them can leak a whole account into a transcript.
    """
    home = os.path.realpath(os.path.expanduser("~"))
    for relative in _SENSITIVE_HOME_PATHS:
        target = os.path.join(home, relative)
        if real == target or real.startswith(target + os.sep):
            return True
    return False


def validate_read_path(resolved: str, cwd: str) -> str | None:
    """Like :func:`validate_path`, but also allows reading common system
    paths (``/proc``, ``/etc``, ``/sys``, ``/usr``, ...). Read-only tools use
    this so inspecting the machine is not blocked; writers keep the strict
    workspace/home confinement."""
    real = os.path.realpath(resolved)
    if _is_sensitive_home_path(real):
        return f"Path '{resolved}' is a credential store; ask the user before reading it"
    error = validate_path(resolved, cwd)
    if error is None:
        return None
    for prefix in _SYSTEM_READ_PREFIXES:
        if real == prefix or real.startswith(prefix + "/"):
            return None
    return error
