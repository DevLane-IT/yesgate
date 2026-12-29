"""Hide what looks like a secret. This is a safety net with known patterns, not a guarantee."""

import re
from fnmatch import fnmatchcase

HIDDEN_LINE = "[line hidden: looks like a secret]"

_BLOCKED = (
    ".env", ".env.*", "*.env", "*.pem", "*.key", "*.p12", "*.pfx", "*.jks", "*.keystore", "*.kdbx", "*.ppk",
    "id_rsa*", "id_dsa*", "id_ecdsa*", "id_ed25519*", ".netrc", "_netrc", ".npmrc", ".pypirc", ".pgpass",
    ".git-credentials", ".htpasswd", "credentials", "credentials.json", "secrets.*", ".dev.vars", "*.tfstate",
    "*.tfstate.*", "*.tfvars", ".envrc", ".my.cnf", ".vault-token", "kubeconfig", ".git", ".ssh", ".gnupg", ".aws",
    ".azure", ".kube", ".docker", ".password-store",
)
_EXAMPLE = (".example", ".sample", ".template", ".dist")

# A line can be as long as a whole file. Each pattern must take a time in proportion to that length, never to its
# square: while a pattern is tried, nothing else in the server moves, not even the time limit of a running command.
# So no pattern starts with an open repetition, and none can start again at each character of one long word.
_LINES = [re.compile(pattern) for pattern in (
    r"\bAKIA[0-9A-Z]{16}\b|\bASIA[0-9A-Z]{16}\b",
    r"\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{30,}",
    r"\bglpat-[A-Za-z0-9_-]{20,}",
    r"\bsk-[A-Za-z0-9_-]{20,}|\b[rs]k_(?:live|test)_[A-Za-z0-9]{16,}",
    r"\bxox[abeoprs]-[A-Za-z0-9-]{10,}",
    r"\bAIza[0-9A-Za-z_-]{35}",
    r"\bnpm_[A-Za-z0-9]{30,}|\bpypi-[A-Za-z0-9_-]{30,}|\bhf_[A-Za-z0-9]{30,}",
    r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8}",
    r"(?i)\bauthorization\s*[:=]\s*[\"']?(?:basic|bearer)\s+\S{8}",
    r"://[^\s/:@]*:[^\s/@]{3,}@",
    r"(?i)(?:password|passwd|passphrase|secret|token|api[_-]?key|private[_-]?key|access[_-]?key)"
    r"[A-Za-z0-9_-]{0,40}+[\"']?\s*[:=]\s*[\"']?(?![\w.]*\()(?!process\.env|os\.environ|import\.meta)"
    r"[^\s\"',;(){}\[\]$<]{8}",
)]
_KEY_BEGIN = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY")
_KEY_END = re.compile(r"-----END [A-Z0-9 ]*PRIVATE KEY")


def blocked(name: str) -> bool:
    """True for a file or folder name that usually holds secrets."""
    name = name.lower()
    if name.endswith(_EXAMPLE):
        return False
    return any(fnmatchcase(name, pattern) for pattern in _BLOCKED)


def _ends_a_key(lines: list[str]) -> bool:
    """True when the text holds the end of a private key and not its beginning."""
    for line in lines:
        if _KEY_BEGIN.search(line):
            return False
        if _KEY_END.search(line):
            return True
    return False


def redact_lines(lines: list[str], cut: bool = False) -> list[str]:
    """Same number of lines, so that line numbers stay true. `cut` says that the beginning of the text is missing."""
    result, in_key = [], cut and _ends_a_key(lines)
    for line in lines:
        begins = _KEY_BEGIN.search(line) is not None
        hide = in_key or begins or any(pattern.search(line) for pattern in _LINES)
        in_key = (in_key or begins) and _KEY_END.search(line) is None
        result.append(HIDDEN_LINE if hide else line)
    return result


def redact(text: str, cut: bool = False) -> str:
    return "\n".join(redact_lines(text.split("\n"), cut))
