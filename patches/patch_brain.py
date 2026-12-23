"""Local fixes applied to the bundled upstream brain at build time.
Each fix references the upstream issue it addresses; drop a patch once
upstream ships it."""
import sys
from pathlib import Path

site = Path(sys.argv[1]) / "freefall"

# #2893: doctor heading says "this Mac" on Windows/Linux
cli = site / "cli.py"
s = cli.read_text()
old = 'print_report("Agent CLIs signed in on this Mac (their own status command only):")'
new = ('_where = "this Mac" if sys.platform == "darwin" else "this computer"\n'
       '    print_report(f"Agent CLIs signed in on {_where} (their own status command only):")')
if old in s:
    cli.write_text(s.replace(old, new)); print("patched #2893 doctor heading")

# #2968: `answer 3 emails are unread` refused (leading number read as X)
draw = site / "draw.py"
s = draw.read_text()
anchor = '''    if verb == "answer" and toks and not starts and not prose_ok:'''
fix = '''    if verb == "answer" and toks and not prose_ok and _number(first) is not None:
        # A leading number is a place only when Y or quoted text follows it;
        # otherwise it is unquoted answer text ("answer 3 emails are unread").
        second = toks[1] if len(toks) > 1 else ""
        if not (_number(second) is not None or _quoted(second)):
            body = rest.lstrip(":").strip().replace('"', '\\\\"')
            toks, starts = ['"' + body + '"'], True
'''
if anchor in s and "unquoted answer text" not in s:
    draw.write_text(s.replace(anchor, fix + anchor)); print("patched #2968 answer parser")
