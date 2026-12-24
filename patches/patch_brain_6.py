"""Sensitive-value privacy fix (v0.3.0-gui.15), applied to the bundled
upstream brain at build time. Idempotent text patches; each prints
"patched ..." and skips silently if its pattern is absent or already
applied. Drop once upstream ships ahamdan-dev's PR (issue #63 thread).

A filled card number, verification code, SSN or IBAN usually sits in a
plain text field, not a password field, so the v13 secure-field strip
left its value in the element table and ax.query replies, on its way to
the planner prompt. Drop ONLY the value (name and frame stay, so the
model can still act and the gate can still ask) when the field names a
card/code/identity/banking/recovery secret, or the value itself is
shaped like a Luhn-valid card number, an SSN, or a mod-97-valid IBAN.
Runs after patch_brain_4.py, whose strip_secure_text it extends.
"""
import sys
from pathlib import Path

site = Path(sys.argv[1]) / "freefall"


def patch(rel, old, new, label):
    p = site / rel
    try:
        s = p.read_text(encoding="utf-8")
    except OSError:
        return
    if old in s and new not in s:
        p.write_text(s.replace(old, new, 1), encoding="utf-8")
        print(f"patched {label}")


patch("elements.py",
      "import asyncio\nimport time\n",
      "import asyncio\nimport re\nimport time\n",
      "privacy sensitive-value re import")

# Sensitive-value check + stripper, extending strip_secure_text so both
# parse_table and the ax_query path (which calls strip_secure_text) are
# covered. Only "value" is dropped; title/label/frame stay.
patch("elements.py",
      '''def strip_secure_text(el: dict) -> dict:
    """`el` without any text keys when it is a password field, so its
    value can never reach a prompt; unchanged otherwise."""
    if _is_secure_field(el):
        return {k: v for k, v in el.items() if k not in TEXT_KEYS}
    return el''',
      '''_SENSITIVE_NAME = re.compile(
    r"card\\s*(number|no\\b|#)|credit\\s*card|debit\\s*card|\\bcvv\\b|\\bcvc\\b"
    r"|verification\\s*code|one[- ]time\\s*(code|passcode|password)|\\botp\\b"
    r"|\\bssn\\b|social\\s*security|national\\s*(id|identity)"
    r"|\\biban\\b|bank\\s*account|routing\\s*number|recovery\\s*code"
    r"|seed\\s*phrase|security\\s*code",
    re.IGNORECASE,
)


def _luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def _iban_ok(value: str) -> bool:
    compact = re.sub(r"\\s+", "", value).upper()
    if not re.fullmatch(r"[A-Z]{2}\\d{2}[A-Z0-9]{11,30}", compact):
        return False
    rearranged = compact[4:] + compact[:4]
    numeric = "".join(
        str(int(ch, 36)) if ch.isalpha() else ch for ch in rearranged)
    return int(numeric) % 97 == 1


def _is_sensitive_value(el: dict) -> bool:
    """A plain field holding a card/code/identity/banking secret: named
    as one (title/label/placeholder/name), or its value is shaped like a
    Luhn-valid card number (13-19 digits), an SSN, or a valid IBAN.
    Luhn/mod-97 keep ordinary order numbers and IDs untouched."""
    value = el.get("value")
    if not isinstance(value, str) or not value.strip():
        return False
    for key in ("title", "label", "placeholder", "name"):
        name = el.get(key)
        if isinstance(name, str) and _SENSITIVE_NAME.search(name):
            return True
    v = value.strip()
    if re.fullmatch(r"\\d{3}-\\d{2}-\\d{4}", v):
        return True
    if re.fullmatch(r"[\\d -]+", v):
        digits = re.sub(r"\\D", "", v)
        if 13 <= len(digits) <= 19 and _luhn_ok(digits):
            return True
    return _iban_ok(v)


def strip_secure_text(el: dict) -> dict:
    """`el` without any text keys when it is a password field, so its
    value can never reach a prompt; without only its value when a plain
    field holds a card/SSN/IBAN-shaped secret (name and frame stay);
    unchanged otherwise."""
    if _is_secure_field(el):
        return {k: v for k, v in el.items() if k not in TEXT_KEYS}
    if _is_sensitive_value(el):
        return {k: v for k, v in el.items() if k != "value"}
    return el''',
      "privacy sensitive-value strip (elements)")

# parse_table: same value-only drop, checking the raw element (its
# "name" is not copied into the table, but still names the field).
patch("elements.py",
      '''        if _secure:
            el["secure"] = True''',
      '''        if _secure:
            el["secure"] = True
        elif _is_sensitive_value(e):
            el.pop("value", None)''',
      "privacy parse_table drops sensitive value")
