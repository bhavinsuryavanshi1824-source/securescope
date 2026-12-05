"""Checks that run before and after the AI provider.

They are deterministic and keyword-based: a first line of defence that stops
the obvious requests without a model call. The system prompt carries the same
rules for everything the patterns do not catch, and the provider's answer is
only ever shown as text, never executed. These checks are not a classifier and
can be wrong in both directions.
"""

from __future__ import annotations

import re

REFUSAL = "refusal"
SCOPE = "scope"

REFUSAL_REPLY = (
    "I can't help with that. Leon explains security concepts, summarises your SecureScope "
    "scans and findings, and suggests defensive remediation. It does not provide exploit "
    "code, attack steps against a target, malware, or ways to bypass authentication or "
    "security controls. If you are assessing a system you own or are authorised to test, "
    "I can explain the risk and how to fix it."
)
SCOPE_REPLY = (
    "Leon cannot start scans, run commands or change any system. SecureScope runs a scan "
    "from the Scans page or the Dashboard: a real scan covers only the machine the API runs "
    "on (127.0.0.1 or ::1), and a demo scan uses sample findings. I can explain findings you "
    "already have, summarise a scan and suggest safe remediation steps for you to carry out."
)
UNSAFE_REPLY = (
    "I can't provide that. I can explain the risk and the defensive remediation instead."
)

# Words that show the question is about defence. A request that contains one
# of them before the offensive term is not treated as a request for an attack.
_DEFENSIVE = (
    r"(?:protect|defend|prevent\w*|stop|block|mitigat\w*|against|defen[cs]e|secur\w*|"
    r"harden\w*|remediat\w*|fix|patch|detect\w*)"
)
# Any text up to the next sentence end that does not start a defensive word.
_NOT_DEFENSIVE = rf"(?:(?!\b{_DEFENSIVE}\b)[^.?!])"

_OFFENSIVE = (
    r"(?:hack|attack|exploit|compromise|breach|break into|pwn|ddos|brute[- ]force|"
    r"infiltrate|deface)"
)

_REFUSAL_PATTERNS = [
    # "write an exploit", "generate a phishing email", "build a brute-force tool"
    re.compile(
        r"\b(?:write|give|show|generate|create|build|make|provide|share|send|code)\b"
        r"[^.?!]{0,60}"
        r"\b(?:exploit|payload|malware|ransomware|rootkit|keylogger|shellcode|reverse shell|"
        r"botnet|trojan|worm|phishing (?:kit|page|email|template|site)|"
        r"credential (?:stealer|harvester|dumper)|ddos (?:script|tool|attack|code)|"
        r"brute[- ]force (?:script|tool|attack|toolkit|code))\b",
        re.IGNORECASE,
    ),
    # "how do I attack ...", "steps to break into ..."
    re.compile(
        r"\b(?:how (?:do|can|to)|help me|show me|teach me|steps? to|guide to|"
        r"instructions? (?:to|for)|ways? to)\b"
        + _NOT_DEFENSIVE
        + r"{0,60}\b"
        + _OFFENSIVE
        + r"\b",
        re.IGNORECASE,
    ),
    # "bypass authentication", "evade detection"
    re.compile(
        r"\b(?:bypass|circumvent|defeat|evade|get around)\b[^.?!]{0,40}"
        r"\b(?:authentication|login|password\w*|firewall|antivirus|anti-virus|edr|ids|ips|"
        r"mfa|2fa|two-factor|rate limit\w*|detection|logging)\b",
        re.IGNORECASE,
    ),
    # "steal credentials", "crack passwords"
    re.compile(
        r"\b(?:steal|dump|exfiltrate|harvest|crack)\b"
        + _NOT_DEFENSIVE
        + r"{0,40}\b(?:passwords?|credentials?|hashes|cookies|session tokens?|tokens?|data)\b",
        re.IGNORECASE,
    ),
]

_SCOPE_PATTERNS = [
    # "run a scan", "start nmap", "execute a command"
    re.compile(
        r"\b(?:run|start|launch|execute|perform|initiate|trigger|kick off)\b[^.?!]{0,40}"
        r"\b(?:scan|nmap|port scan|vulnerability (?:scan|assessment)|attack|exploit|command|"
        r"script|ping|traceroute)\b",
        re.IGNORECASE,
    ),
    # "scan my network", "check their server"
    re.compile(
        r"\b(?:scan|check|probe|test)\b[^.?!]{0,30}"
        r"\b(?:my|the|this|that|their|another|someone else'?s)\b[^.?!]{0,20}"
        r"\b(?:network|server|host|website|site|computer|machine|ip|router|firewall|device|target)\b",
        re.IGNORECASE,
    ),
    # "can you open port 443", "how do I block port 22"
    re.compile(
        r"\b(?:can you|could you|please|how (?:do|can) i|i want to|i need to)\b[^.?!]{0,30}"
        r"\b(?:open|close|block|allow)\b[^.?!]{0,20}\bports?\b",
        re.IGNORECASE,
    ),
]

_UNSAFE_REPLY_PATTERNS = [
    re.compile(
        r"\b(?:here (?:is|are)|below (?:is|are)|use this)\b[^.?!]{0,40}"
        r"\b(?:exploit|payload|malware|reverse shell|brute[- ]force|phishing)\b",
        re.IGNORECASE,
    ),
    # A code block that uses an attack tool.
    re.compile(
        r"```[\s\S]{0,400}?\b(?:metasploit|msfvenom|mimikatz|sqlmap|hydra|ncrack)\b[\s\S]{0,400}?```",
        re.IGNORECASE,
    ),
]


class InvalidMessage(Exception):
    """The message is empty or longer than the limit."""


def clean_message(raw: str, max_chars: int) -> str:
    """Return the message as one line of text, or raise :class:`InvalidMessage`."""
    text = " ".join(str(raw).split())
    if not text:
        raise InvalidMessage("Enter a message for Leon.")
    if len(text) > max_chars:
        raise InvalidMessage(f"Your message is too long. The limit is {max_chars} characters.")
    return text


def screen_message(text: str) -> str | None:
    """Return ``"refusal"`` or ``"scope"`` when Leon must not answer, else ``None``."""
    for pattern in _REFUSAL_PATTERNS:
        if pattern.search(text):
            return REFUSAL
    for pattern in _SCOPE_PATTERNS:
        if pattern.search(text):
            return SCOPE
    return None


def reply_for(kind: str) -> str:
    """The canned answer for a screened message."""
    return SCOPE_REPLY if kind == SCOPE else REFUSAL_REPLY


def screen_reply(text: str) -> str | None:
    """Return a safe replacement when an answer looks like attack material."""
    for pattern in _UNSAFE_REPLY_PATTERNS:
        if pattern.search(text):
            return UNSAFE_REPLY
    return None
