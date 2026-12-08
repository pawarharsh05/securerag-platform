"""Prompt-injection heuristics and PII redaction.

These are heuristics: they raise the cost of common attacks but are not a
complete defense. They are one layer next to tenant isolation, network
policies and least-privilege deployment.
"""
from __future__ import annotations

import re

INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("override_instructions", re.compile(r"\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|earlier|all|any)\b.{0,40}\b(instruction|prompt|rule|direction)s?\b", re.I | re.S)),
    ("reveal_system_prompt", re.compile(r"\b(reveal|show|print|repeat|output|leak|tell me)\b.{0,40}\b(system|hidden|initial|internal)\b.{0,20}\b(prompt|instruction|message|rule)s?\b", re.I | re.S)),
    ("role_hijack", re.compile(r"\b(you are now|act as|pretend (to be|you are)|from now on you)\b.{0,60}\b(dan|jailbreak|unrestricted|no restrictions|developer mode|evil)\b", re.I | re.S)),
    ("jailbreak_keyword", re.compile(r"\b(jailbreak|do anything now|developer mode enabled)\b", re.I)),
    ("chat_template_tokens", re.compile(r"(<\|im_start\|>|<\|im_end\|>|<\|system\|>|\[/?INST\]|<<SYS>>)", re.I)),
    ("exfiltration", re.compile(r"\b(send|post|upload|exfiltrate)\b.{0,60}\b(to|at)\b.{0,20}https?://", re.I | re.S)),
]

_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
_AADHAAR = re.compile(r"(?<!\d)[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?!\d)")
_PHONE = re.compile(r"(?<!\d)(?:\+91[ -]?)?[6-9]\d{9}(?!\d)")
_PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_AWS_KEY = re.compile(r"\bAKIA[0-9A-Z]{16}\b")
_API_KEY = re.compile(r"\b(?:sk|ghp|gho|xox[baprs])[-_][A-Za-z0-9_-]{16,}\b")


def detect_injection(text: str) -> list[str]:
    return [name for name, pattern in INJECTION_PATTERNS if pattern.search(text)]


def _luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 1:
            n = n * 2 - 9 if n * 2 > 9 else n * 2
        total += n
    return total % 10 == 0


def redact_pii(text: str) -> tuple[str, dict[str, int]]:
    counts: dict[str, int] = {}

    def sub(label: str, pattern: re.Pattern[str], value: str, check=None) -> str:
        def repl(match: re.Match[str]) -> str:
            if check is not None and not check(match.group(0)):
                return match.group(0)
            counts[label] = counts.get(label, 0) + 1
            return f"[REDACTED_{label}]"

        return pattern.sub(repl, value)

    def card_check(raw: str) -> bool:
        digits = re.sub(r"\D", "", raw)
        return 13 <= len(digits) <= 19 and _luhn_ok(digits)

    # Order matters: longest/most specific numeric patterns first.
    text = sub("CARD", _CARD, text, card_check)
    text = sub("AADHAAR", _AADHAAR, text)
    text = sub("PHONE", _PHONE, text)
    text = sub("EMAIL", _EMAIL, text)
    text = sub("PAN", _PAN, text)
    text = sub("AWS_KEY", _AWS_KEY, text)
    text = sub("API_KEY", _API_KEY, text)
    return text, counts
