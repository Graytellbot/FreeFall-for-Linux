"""Privacy fix (v0.3.0-gui.13), applied to the bundled upstream brain at
build time. Idempotent text patches; each prints "patched ..." and skips
silently if its pattern is absent or already applied. Drop once upstream
ships the fix (ahamdan-dev's PR, upstream issue #63 thread).

The element table dropped a password field's text only for three exact
role spellings (SECURE_ROLES), while the safety gate matches substrings
("secure"/"password" in role+subrole, or secure:true). Any other client
spelling -- "Password", "password-text", "secure text field", an
AXSecureTextField subrole, secure:true on a plain role -- kept its value
and reached the planner prompt. ax_query() returned raw element dicts
with no filter at all. One normalized check now covers both paths.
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


# Normalized secure-field check + stripper, next to TEXT_KEYS in elements.py.
patch("elements.py",
      'TEXT_KEYS = ("title", "label", "placeholder", "id", "value", "help", "ancestor", "dialog")',
      'TEXT_KEYS = ("title", "label", "placeholder", "id", "value", "help", "ancestor", "dialog")\n'
      '\n'
      '\n'
      'def _is_secure_field(el: dict) -> bool:\n'
      '    """A password field under any client spelling: role+subrole\n'
      '    lowercased with separators stripped, containing "secure" or\n'
      '    "password" (AXSecureTextField, "Password", "password-text",\n'
      '    "secure text field"), or an explicit secure flag. Matches the\n'
      '    safety gate\'s substring rule instead of exact role spellings."""\n'
      '    if el.get("secure") is True:\n'
      '        return True\n'
      '    role = "".join(\n'
      '        ch for ch in f"{el.get(\'role\') or \'\'}{el.get(\'subrole\') or \'\'}"\n'
      '        .lower() if ch.isalnum())\n'
      '    return "secure" in role or "password" in role\n'
      '\n'
      '\n'
      'def strip_secure_text(el: dict) -> dict:\n'
      '    """`el` without any text keys when it is a password field, so its\n'
      '    value can never reach a prompt; unchanged otherwise."""\n'
      '    if _is_secure_field(el):\n'
      '        return {k: v for k, v in el.items() if k not in TEXT_KEYS}\n'
      '    return el',
      "privacy secure-field check (elements)")

# parse_table: use the normalized check, and mark the element secure so
# the gate still recognises it when the role spelling alone would not.
patch("elements.py",
      '''        for k in () if role in SECURE_ROLES else TEXT_KEYS:
            v = _clean_text(e.get(k))
            if v:
                el[k] = v''',
      '''        _secure = _is_secure_field(e)
        for k in () if _secure else TEXT_KEYS:
            v = _clean_text(e.get(k))
            if v:
                el[k] = v
        if _secure:
            el["secure"] = True''',
      "privacy parse_table drops secure text")

# ax_query: filter the raw element dicts before Live matching or choice
# questions can quote a password field's value.
patch("server/session.py",
      "from ..elements import ElementStore",
      "from ..elements import ElementStore, strip_secure_text",
      "privacy ax_query import")
patch("server/session.py",
      'return [e for e in reply.get("elements", []) if isinstance(e, dict)]',
      'return [strip_secure_text(e) for e in reply.get("elements", [])\n'
      '                if isinstance(e, dict)]',
      "privacy ax_query strips secure text")
