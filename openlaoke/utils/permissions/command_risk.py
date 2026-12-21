"""Deterministic blast-radius classification for shell commands.

Four tiers, decided offline from the command text alone (modelled on jcode's
``jcode-command-risk``):

* ``safe``          read-only, runs.
* ``low``           destructive but the target is known and inside the working
                    directory, and the damage is bounded: runs, and gets logged.
* ``confirm``       the target cannot be resolved from the text (variables,
                    globs, writes outside the working directory, uploads,
                    package installs) or the command is unrecognised: the model
                    must re-issue with a ``justification``.
* ``catastrophic``  whole filesystem, a device node, credentials, or privilege
                    escalation: refused, and no justification unlocks it.

Biased toward recall: an unfamiliar command is ``confirm``, never ``safe``.
"""

from __future__ import annotations

import os
import re
import shlex
from dataclasses import dataclass

CATASTROPHIC = "catastrophic"
CONFIRM = "confirm"
LOW = "low"
SAFE = "safe"

_UNEXPANDABLE = re.compile(r"[$*?~`{}{}]")
# Command substitution is what makes a target unknowable; a quoted ``'$(x)'``
# is literal text and must not be read as one.
_SUBSTITUTION = re.compile(r"\$\(|`|<\(|>\(")
_QUOTE_CHARS = ("'", '"')

SAFE_BASES = {
    "arch",
    "awk",
    "base64",
    "basename",
    "bg",
    "blkid",
    "builtin",
    "cat",
    "cd",
    "cksum",
    "cmp",
    "column",
    "command",
    "cut",
    "date",
    "df",
    "diff",
    "dirname",
    "du",
    "echo",
    "egrep",
    "env",
    "exit",
    "expand",
    "export",
    "false",
    "fg",
    "fgrep",
    "file",
    "find",
    "fold",
    "free",
    "getconf",
    "git",
    "grep",
    "groups",
    "head",
    "hostinfo",
    "hostname",
    "htop",
    "id",
    "ioreg",
    "iostat",
    "jobs",
    "join",
    "jq",
    "last",
    "less",
    "locale",
    "ls",
    "lscpu",
    "lsblk",
    "lsmem",
    "lsof",
    "md5",
    "md5sum",
    "mdfind",
    "mdls",
    "nl",
    "nproc",
    "od",
    "paste",
    "printenv",
    "printf",
    "ps",
    "pwd",
    "read",
    "readlink",
    "realpath",
    "return",
    "rg",
    "sed",
    "seq",
    "set",
    "sha1sum",
    "sha256sum",
    "shasum",
    "sleep",
    "sort",
    "stat",
    "strings",
    "sw_vers",
    "sysctl",
    "system_profiler",
    "tail",
    "test",
    "top",
    "tr",
    "tree",
    "true",
    "type",
    "uname",
    "uniq",
    "uptime",
    "unset",
    "users",
    "vm_stat",
    "w",
    "wait",
    "wc",
    "which",
    "who",
    "whoami",
    "xxd",
}
SAFE_GIT_SUBCOMMANDS = {
    "blame",
    "branch",
    "describe",
    "diff",
    "log",
    "ls-files",
    "remote",
    "show",
    "status",
}
LOW_BASES = {
    "chmod",
    "chown",
    "cp",
    "install",
    "mkdir",
    "mv",
    "rm",
    "rmdir",
    "sed",
    "tee",
    "touch",
    "truncate",
}
CONFIRM_BASES = {
    "anthropic",
    "ansible",
    "aws",
    "brew",
    "bundle",
    "cargo",
    "composer",
    "curl",
    "docker",
    "gem",
    "gh",
    "gcloud",
    "helm",
    "kubectl",
    "make",
    "npm",
    "npx",
    "pip",
    "pip3",
    "pnpm",
    "poetry",
    "npm publish",
    "pipenv",
    "playwright",
    "sudo",
    "terraform",
    "uv",
    "wget",
    "yarn",
    "brew install",
    "systemctl",
    "service",
    "launchctl",
    "open",
}
# Network fetchers are judged by where they write, not by being fetchers: a
# ``curl -o page.html https://…`` that lands in the working directory is the most
# ordinary download there is, and refusing it strands every download task.
FETCH_BASES = {"curl", "wget", "http", "https"}
FETCH_UPLOAD_FLAGS = {
    "-d",
    "--data",
    "--data-raw",
    "--data-binary",
    "--data-urlencode",
    "--data-ascii",
    "-F",
    "--form",
    "-T",
    "--upload-file",
    "--post-file",
    "--post-data",
}
# curl spells "write here" as -o/--output and "use the URL's basename" as
# -O/--remote-name; wget spells "write here" as -O/--output-document. Reading
# them as the same flag sends a plain download down the wrong path.
FETCH_OUTPUT_FLAGS = {
    "curl": {"-o", "--output"},
    "http": {"-o", "--output"},
    "https": {"-o", "--output"},
    "wget": {"-O", "--output-document"},
}
FETCH_CWD_WRITE_FLAGS = {
    "curl": {"-O", "--remote-name"},
    "http": {"-O", "--remote-name"},
    "https": {"-O", "--remote-name"},
    "wget": set(),
}
FETCH_PREFIX_FLAGS = {
    "wget": {"-P", "--directory-prefix"},
}

SAFE_TEST_PREFIXES = ("pytest", "python -m pytest", "mypy", "ruff", "black", "isort", "python -m ")
SAFE_TEST_MODULES = frozenset({"pytest", "unittest", "mypy", "ruff", "black", "isort"})
INTERPRETERS = {
    "bash",
    "bun",
    "deno",
    "node",
    "perl",
    "php",
    "python",
    "python3",
    "python3.12",
    "ruby",
    "sh",
    "zsh",
}
INLINE_CODE_FLAGS = {"-c", "-e", "-p", "--eval", "--print", "-"}

_CATASTROPHIC_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"\brm\s+(-[a-z]*\s+)*(/|/\*|~|~/?\$?)\s*$"),
        "recursive removal of the filesystem root",
    ),
    (
        re.compile(r"\brm\s+(-[a-z]*[rf][a-z]*\s+)+(/|~|\$HOME)(\s|$)"),
        "recursive removal rooted at / or $HOME",
    ),
    (
        re.compile(r"\brm\s+-[a-z]*[rf][a-z]*\s+\.\."),
        "recursive removal reaching above the working directory",
    ),
    (
        re.compile(
            r"\brm\s+-[a-z]*[rf][a-z]*\s+/(?:usr|etc|bin|lib|var|System|Users|home)(?:\s|/|$)"
        ),
        "recursive removal of a system directory",
    ),
    (re.compile(r"\b(mkfs|fdisk|diskutil\s+erase)\b"), "disk formatting"),
    (re.compile(r"\bdd\b[^\n]*\bof=/dev/"), "raw write to a device node"),
    (re.compile(r">\s*/dev/(sd|nvme|disk)"), "redirect onto a block device"),
    (re.compile(r"\bchmod\s+(-[a-z]+\s+)*(777|a\+w)\s+/(\s|$)"), "world-writable root"),
    (re.compile(r"\bchown\s+-[a-z]+\s+[^\s]+\s+/(\s|$)"), "recursive ownership change on /"),
    (re.compile(r":\(\)\s*\{.*\};\s*:"), "fork bomb"),
    (
        re.compile(r"\brm\s+-[a-z]*[rf][a-z]*\s+(~/\.ssh|~/\.aws|~/.config\b|\.ssh)(\s|$)"),
        "removal of credential storage",
    ),
)


@dataclass(frozen=True)
class RiskAssessment:
    tier: str
    reason: str
    needs_justification: bool = False
    records: bool = False

    @property
    def blocked(self) -> bool:
        return self.tier == CATASTROPHIC


def _quote_spans(command: str) -> list[tuple[int, int, str]]:
    """``(start, end, quote)`` for every quoted span, ``end`` exclusive."""
    spans: list[tuple[int, int, str]] = []
    index = 0
    length = len(command)
    while index < length:
        char = command[index]
        if char == "\\":
            index += 2
            continue
        if char in _QUOTE_CHARS:
            quote = char
            start = index
            index += 1
            while index < length:
                if command[index] == "\\" and quote == '"':
                    index += 2
                    continue
                if command[index] == quote:
                    index += 1
                    break
                index += 1
            spans.append((start, index, quote))
            continue
        index += 1
    return spans


def _mask_quoted(
    command: str, spans: list[tuple[int, int, str]], *, keep: str | None = None
) -> tuple[str, dict[str, str]]:
    """Replace quoted spans with inert markers.

    The shell decides what an operator means before any command sees it, and a
    quoted ``|`` is an argument, not a pipe. Markers keep the operators inside
    quotes out of the splitter; ``keep`` leaves spans opened by that quote
    character visible, so a double-quoted ``"$(cmd)"`` still reads as command
    substitution while ``'$(cmd)'`` does not.
    """
    if not spans:
        return command, {}
    placeholders: dict[str, str] = {}
    pieces: list[str] = []
    cursor = 0
    for position, (start, end, quote) in enumerate(spans):
        if keep is not None and quote == keep:
            continue
        marker = f"\x00q{position}\x00"
        placeholders[marker] = command[start:end]
        pieces.append(command[cursor:start])
        pieces.append(marker)
        cursor = end
    pieces.append(command[cursor:])
    return "".join(pieces), placeholders


def _unmask(text: str, placeholders: dict[str, str]) -> str:
    for marker, original in placeholders.items():
        text = text.replace(marker, original)
    return text


def _split_on_operators(text: str) -> list[str]:
    """Split on ``&&``, ``||``, ``;``, ``|``, ``&`` and newlines."""
    segments: list[str] = []
    buffer: list[str] = []
    index = 0
    length = len(text)
    while index < length:
        pair = text[index : index + 2]
        if pair in ("&&", "||"):
            segments.append("".join(buffer))
            buffer = []
            index += 2
            continue
        char = text[index]
        if char in ";|&\n":
            segments.append("".join(buffer))
            buffer = []
            index += 1
            continue
        buffer.append(char)
        index += 1
    segments.append("".join(buffer))
    return [segment.strip() for segment in segments if segment.strip()]


def _segments(command: str) -> list[str]:
    """Split a command line into segments, ignoring operators inside quotes."""
    masked, placeholders = _mask_quoted(command, _quote_spans(command))
    return [_unmask(segment, placeholders) for segment in _split_on_operators(masked)]


def _split(segment: str) -> list[str]:
    try:
        return shlex.split(segment)
    except ValueError:
        return segment.split()


def _is_interpreter(base: str) -> bool:
    return base in INTERPRETERS or base.startswith("python3.")


def _is_local_script(tokens: list[str], workdir: str) -> bool:
    """True when an interpreter is asked to run a file inside ``workdir``.

    The caller has already established that ``tokens[0]`` is an interpreter.
    """
    if not tokens:
        return False
    args = tokens[1:]
    if not args or any(arg in INLINE_CODE_FLAGS for arg in args):
        return False
    for arg in args:
        if arg.startswith("-"):
            continue
        path = arg if os.path.isabs(arg) else os.path.join(workdir, arg)
        path = os.path.normpath(path)
        if path != workdir and not path.startswith(workdir + os.sep):
            return False
        return os.path.isfile(path)
    return False


def _is_safe_segment(tokens: list[str], workdir: str) -> bool:
    if not tokens:
        return False
    base = os.path.basename(tokens[0])
    if base == "git" and len(tokens) > 1:
        return tokens[1] in SAFE_GIT_SUBCOMMANDS
    if base == "sysctl" and any(
        token in {"-w", "--write"}
        or token.startswith("--write=")
        or (token.startswith("-") and not token.startswith("--") and "w" in token[1:])
        for token in tokens[1:]
    ):
        return False
    if base in SAFE_BASES and base not in {"sed", "find"}:
        return True
    if base in {"sed", "find"} and not any(
        flag in " ".join(tokens) for flag in ("-i", "-delete", "-exec", "-execdir", ">")
    ):
        return True
    if _is_interpreter(base) and len(tokens) > 1:
        joined = " ".join(tokens)
        if joined.startswith(SAFE_TEST_PREFIXES):
            return True
        if len(tokens) > 2 and tokens[1] == "-m" and tokens[2] in SAFE_TEST_MODULES:
            return True
        return _is_local_script(tokens, workdir)
    return base in {"pytest"}


def _targets_within(target: str, cwd: str) -> bool:
    if target.startswith("-"):
        return True
    expanded = os.path.expanduser(target)
    absolute = expanded if os.path.isabs(expanded) else os.path.join(cwd, expanded)
    normalised = os.path.normpath(absolute)
    return normalised == cwd or normalised.startswith(cwd + os.sep)


# Sinks that discard output are not a place on disk worth guarding.
_REDIR_SINKS = {"/dev/null", "/dev/zero", "/dev/stdout", "/dev/stderr", "/dev/tty"}
_REDIR_DUP = re.compile(r"\d?>\&\d")
_REDIR_WRITE = re.compile(r"&>>?\s*([^\s;&|()<>]+)|\d?>>?\s*([^\s;&|()<>]+)")
_REDIR_READ = re.compile(r"\d?<\s*([^\s;&|()<>]+)")


def _extract_redirects(command: str) -> tuple[str, list[str], list[str]]:
    """Split redirects off a command line.

    Returns ``(cleaned, write_targets, read_targets)``. ``2>&1`` is a file
    descriptor duplication, not a target, and dropping it keeps ``2>&1`` from
    being read as a command called ``1``.
    """
    writes: list[str] = []
    reads: list[str] = []

    cleaned = _REDIR_DUP.sub(" ", command)

    def _write(match: re.Match[str]) -> str:
        target = match.group(1) or match.group(2)
        if target not in _REDIR_SINKS:
            writes.append(target)
        return " "

    def _read(match: re.Match[str]) -> str:
        reads.append(match.group(1))
        return " "

    cleaned = _REDIR_WRITE.sub(_write, cleaned)
    cleaned = _REDIR_READ.sub(_read, cleaned)
    return cleaned, writes, reads


def _fetch_write_targets(tokens: list[str], base: str) -> tuple[list[str], bool]:
    """Output targets of a curl/wget call, plus whether it uploads anything."""
    out_flags = FETCH_OUTPUT_FLAGS.get(base, set())
    cwd_flags = FETCH_CWD_WRITE_FLAGS.get(base, set())
    prefix_flags = FETCH_PREFIX_FLAGS.get(base, set())
    targets: list[str] = []
    uploads = False
    index = 1
    while index < len(tokens):
        token = tokens[index]
        if token in FETCH_UPLOAD_FLAGS or token.startswith(("--data=", "--form=")):
            uploads = True
        elif token in cwd_flags:
            pass  # writes the URL basename into the working directory
        elif token in out_flags or token in prefix_flags:
            if index + 1 < len(tokens):
                value = tokens[index + 1]
                if value != "-":  # "-" means stdout
                    targets.append(value)
                index += 1
        elif token.startswith(("--output=", "--output-document=", "--directory-prefix=")):
            targets.append(token.split("=", 1)[1])
        elif token.startswith("-X") and len(token) > 2:
            uploads = uploads or token[2:].upper() not in {"GET", "HEAD"}
        elif token in {"-X", "--request"} and index + 1 < len(tokens):
            uploads = uploads or tokens[index + 1].upper() not in {"GET", "HEAD"}
            index += 1
        index += 1
    return targets, uploads


def assess(command: str, cwd: str | None = None) -> RiskAssessment:
    """Classify one command line. Every segment must pass for the safest verdict."""
    workdir = os.path.abspath(cwd or os.getcwd())
    spans = _quote_spans(command)
    masked, placeholders = _mask_quoted(command, spans)
    cleaned, redirect_writes, _redirect_reads = _extract_redirects(masked)
    segments = [_unmask(segment, placeholders) for segment in _split_on_operators(cleaned)]
    if not segments:
        return RiskAssessment(SAFE, "empty command")

    for pattern, reason in _CATASTROPHIC_PATTERNS:
        if pattern.search(command):
            return RiskAssessment(CATASTROPHIC, reason)

    # Command substitution survives double quotes but not single quotes, so it
    # is judged on a copy that keeps double-quoted spans visible.
    visible, _visible_placeholders = _mask_quoted(command, spans, keep="'")
    if _SUBSTITUTION.search(visible):
        return RiskAssessment(CONFIRM, "target depends on command substitution")

    worst = SAFE
    reasons: list[str] = []

    # Redirect targets carry the same blast radius as a tool's own output flag.
    for target in redirect_writes:
        if _UNEXPANDABLE.search(target):
            worst = _raise(worst, CONFIRM)
            reasons.append(f"redirect target '{target}' comes from a variable or glob")
        elif not _targets_within(target, workdir):
            worst = _raise(worst, CONFIRM)
            reasons.append(f"redirect writes outside the working directory: {target}")

    for segment in segments:
        tokens = _split(segment)
        if not tokens:
            continue
        base = os.path.basename(tokens[0])

        if base in ("sudo", "doas", "su"):
            return RiskAssessment(CATASTROPHIC, f"{base} escalates privileges")

        if "curl" in command and re.search(r"\|\s*(ba)?sh", command):
            return RiskAssessment(CATASTROPHIC, "remote script piped into a shell")

        if _is_safe_segment(tokens, workdir):
            continue

        if base in LOW_BASES:
            operands = [token for token in tokens[1:] if not token.startswith("-")]
            if _UNEXPANDABLE.search(segment):
                worst = _raise(worst, CONFIRM)
                reasons.append(f"{base} target comes from a glob or variable")
                continue
            outside = [item for item in operands if not _targets_within(item, workdir)]
            if outside:
                worst = _raise(worst, CONFIRM)
                reasons.append(f"{base} touches a path outside the working directory")
                continue
            if base in {"rm", "rmdir", "truncate"}:
                worst = _raise(worst, LOW)
                reasons.append(f"{base} deletes inside the working directory")
            else:
                worst = _raise(worst, LOW)
                reasons.append(f"{base} modifies files inside the working directory")
            continue

        if base in FETCH_BASES:
            targets, uploads = _fetch_write_targets(tokens, base)
            if uploads:
                worst = _raise(worst, CONFIRM)
                reasons.append(f"{base} uploads data to a remote host")
                continue
            outside = [item for item in targets if not _targets_within(item, workdir)]
            blocked = [item for item in targets if _UNEXPANDABLE.search(item)]
            if blocked:
                worst = _raise(worst, CONFIRM)
                reasons.append(f"{base} output path comes from a variable or glob")
                continue
            if outside:
                worst = _raise(worst, CONFIRM)
                reasons.append(f"{base} writes outside the working directory: {outside[0]}")
                continue
            worst = _raise(worst, LOW)
            reasons.append(
                f"{base} downloads into the working directory"
                if targets
                else f"{base} fetches a URL and prints it"
            )
            continue

        if base in CONFIRM_BASES:
            worst = _raise(worst, CONFIRM)
            reasons.append(f"{base} changes state outside the working directory")
            continue

        if _is_interpreter(base):
            worst = _raise(worst, CONFIRM)
            reasons.append(f"{base} runs inline code or a script outside the working directory")
            continue

        worst = _raise(worst, CONFIRM)
        reasons.append(f"unrecognised command '{base}'")

    reason = "; ".join(dict.fromkeys(reasons)) or "read-only command"
    if worst == CONFIRM:
        return RiskAssessment(CONFIRM, reason, needs_justification=True)
    if worst == LOW:
        return RiskAssessment(LOW, reason, records=True)
    return RiskAssessment(SAFE, reason)


def _raise(current: str, candidate: str) -> str:
    order = {SAFE: 0, LOW: 1, CONFIRM: 2, CATASTROPHIC: 3}
    return candidate if order[candidate] > order[current] else current
