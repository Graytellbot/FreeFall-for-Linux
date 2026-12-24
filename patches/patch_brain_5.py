"""Password-manager coverage (v0.3.0-gui.14), applied to the bundled
upstream brain at build time. Idempotent text patches; each prints
"patched ..." and skips silently if its pattern is absent or already
applied. Drop once upstream ships kpharthiban's PR (upstream issue #63).

Keeper, Enpass, NordPass and Password Safe were missing from the
password-manager lists, so their windows could go out unmasked. The Rust
client's PASSWORD_MANAGER_APPS list is in upstream's prebuilt binary and
cannot be patched from this bundle; these are the brain-side mitigations:
the capture exclusion bundle IDs, and a gate rule that always asks before
clicking or typing in a password-manager app.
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


# Capture exclusion: add the four missing password managers (with the
# bundle-id spellings their macOS/Linux builds use) so ScreenCaptureKit
# frames never include them.
patch("capture/backends.py",
      '        "com.apple.SecurityAgent",\n',
      '        "com.apple.SecurityAgent",\n'
      '        # Keeper, Enpass, NordPass, Password Safe (gui.14): missing\n'
      '        # upstream, so their windows went out unmasked.\n'
      '        "com.keepersecurity.keeper",\n'
      '        "com.keepersecurity.Keeper",\n'
      '        "io.enpass.Enpass",\n'
      '        "com.enpass.Enpass",\n'
      '        "com.nordpass.NordPass",\n'
      '        "com.nordpass.nordpass",\n'
      '        "org.passwordsafe.PasswordSafe",\n'
      '        "org.pwsafe.PasswordSafe",\n',
      "privacy password-manager bundle ids (capture)")

# Gate: a normalized password-manager app check, next to SECURE_ROLES.
patch("safety/gate.py",
      'SECURE_ROLES = ("secure", "password")\n',
      'SECURE_ROLES = ("secure", "password")\n'
      '\n'
      '# Password-manager apps (gui.14): clicking or typing in one always\n'
      '# asks, like entering credentials. The Rust client frame blackout\n'
      '# list missed Keeper/Enpass/NordPass/Password Safe; this brain-side\n'
      '# rule covers them (and the managers already listed) until upstream\n'
      '# ships the client fix. Normalized: lowercase, alphanumerics only,\n'
      '# so "Enpass", "io.enpass.Enpass" and "keeperpasswordmanager" match.\n'
      'PASSWORD_MANAGER_APPS = (\n'
      '    "keeperpasswordmanager",\n'
      '    "keeper",\n'
      '    "enpass",\n'
      '    "nordpass",\n'
      '    "passwordsafe",\n'
      '    "1password",\n'
      '    "bitwarden",\n'
      '    "keepass",\n'
      '    "keepassxc",\n'
      '    "dashlane",\n'
      '    "lastpass",\n'
      '    "protonpass",\n'
      '    "seahorse",\n'
      '    "kwallet",\n'
      '    "kwalletmanager",\n'
      ')\n'
      '\n'
      '\n'
      'def password_manager_app(name: object) -> str:\n'
      '    """The password manager `name` (an app name or bundle id) is, or\n'
      '    "". Whole-name or dotted-component match, so a document or page\n'
      '    merely mentioning a manager does not count."""\n'
      '    if not isinstance(name, str) or not name.strip():\n'
      '        return ""\n'
      '    parts = ["".join(ch for ch in p.lower() if ch.isalnum())\n'
      '             for p in name.replace("/", ".").split(".")]\n'
      '    whole = "".join(ch for ch in name.lower() if ch.isalnum())\n'
      '    for manager in PASSWORD_MANAGER_APPS:\n'
      '        if whole == manager or manager in parts:\n'
      '            return manager\n'
      '    return ""\n',
      "privacy password-manager app check (gate)")

# Gate: apply it in assess(), where the frontmost app is known, with the
# same forced-confirm verdict always_ask uses. Runs before the fast path,
# so a named field in a password manager cannot skip the decider.
patch("safety/gate.py",
      '        if always := self.always_ask(cmd, under, targets, context, screen):\n',
      '        if cmd.verb in CHECK_VERBS and (manager := password_manager_app(app)):\n'
      '            return Verdict(\n'
      '                "confirm",\n'
      '                f"always asks: credentials: {cmd.verb} in password manager {manager}",\n'
      '                force=True,\n'
      '            )\n'
      '        if always := self.always_ask(cmd, under, targets, context, screen):\n',
      "privacy password-manager gate rule")
