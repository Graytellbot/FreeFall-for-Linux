#!/usr/bin/env python3
"""Freefall for Linux — a futuristic GUI around the upstream Freefall client.

Upstream Freefall (MIT, https://github.com/walidboulanouar/freefall) ships a
menu-bar GUI on macOS and a command-line client on Linux. This GUI keeps the
full upstream Linux client and Python brain untouched and puts a friendly
window in front of them: type what you want, pick a mode, press Run.

Design: Space Grotesk headings + Inter body/labels + JetBrains Mono log/data only,
bundled in fonts/ and registered with fontconfig at startup so the app looks
identical on every machine (no fallback-font surprises). Solid brand orange is
reserved for the primary action and the active selection; everything else is warm
off-white, white cards and charcoal.

Safety defaults mirror upstream: Dry-run is the default mode, nothing is
sent before you tick the consent box, and your API key is passed to the
brain through its environment only — it is never written to disk.
"""

import json
import os
import re
import shutil
import time
import urllib.parse
import zipfile
import queue
import signal
import socket
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

APP_NAME = "Freefall"
VERSION = "0.3.0-gui.16"
# Password managers Freefall refuses to run in unless the user
# edits the list in Safety (gui.14; the client frame blackout
# missed these four upstream).
NEVER_TOUCH_DEFAULT = "keeper, enpass, nordpass, password safe"
BRAIN_PORT = 8765

BG = "#fbf8f4"
CARD = "#ffffff"
INK = "#1c1713"
# Semantic tokens (ui-ux-pro-max: body/muted text >= 4.5:1 on BG and CARD;
# ratios measured: MUTED 5.8:1, FAINT 4.8:1, ACCENT_DARK 4.8:1 on BG)
MUTED = "#6f5d4f"
FAINT = "#7d6a5a"
ACCENT = "#ec5a2c"        # brand orange (fills/large text)
ACCENT2 = "#f97316"
ACCENT_DARK = "#c2410c"   # orange for small text / focus rings
ACCENT_SOFT = "#ffeee2"
BORDER = "#e9ddcf"  # hairline
SIDEBAR = "#191310"
SIDEBAR_CARD = "#241b15"
SIDEBAR_MUTED = "#c4ab97"  # 8.4:1 on SIDEBAR
# shadcn/ui Sidebar tokens (dark variant, brand-tinted)
SB_BG = "#191310"             # --sidebar
SB_FG = "#f5ede4"             # --sidebar-foreground
SB_MUTED = "#c4ab97"          # group labels / inactive icons
SB_ACCENT = "#2b2019"         # --sidebar-accent (hover + active bg)
SB_ACCENT_FG = "#f5ede4"      # --sidebar-accent-foreground
SB_PRIMARY = "#ec5a2c"        # --sidebar-primary (active indicator/icon)
SB_BORDER = "#33261c"         # --sidebar-border
SB_WIDTH, SB_RAIL = 208, 56   # expanded / icon-rail widths
GREEN = "#177245"
AMBER = "#b45309"
RED = "#c62f35"
R_CARD = 16               # consistent corner radii
R_CTRL = 12
SPACE = 8                 # 8pt spacing rhythm
LOG_BG = "#17110d"
LOG_FG = "#ffd9bd"

# Lucide icons (ISC, lucide.dev), 16px PNGs rendered from gui/icons/*.svg
# by tools/render_icons.py and embedded so the AppImage is self-contained.
ICONS_B64 = {
    "cpu:accent": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAACoUlEQVR42p2TTWtTWxSG37X2PuekCRjNbana4sdEpG1671RRiz+ggxLiZ0FHfgxFBMGBOLjgL/C2dyC3oBAMIjhzJOrIkZjWiCOxaG2prdE2TU723ms50AiCg3Lf+cNaL+tZhB/RMgxQRiN5Pb6WytNd1frq4smRA1ZZeiu1543yUMFZPtK7b+4h6iCqIgAAdWGqIrwtD23f3mM/rnu5iIy7i7Z9BKUsetxhtKJTW2Iz9WnD7R6o1ucfj8EefQJPeh1MNyCfThTP5BL8bYkGOgJ4UWQMwTJh3QksERJLcEGWmx1c6a3Mzuh1MD0eG7PF3Y1+8qEWMdVaPvxnYTqeJWVwAAUVJcvgjEiIeqw540T/VGtGZ99tXeLi4Mp4Fvo+H5tCW8Kt/kp9Jg3hZd4YEMSQks1bqy7Ii/5KfabpdSofm0IW+r44uDJuY0metZBeEPA/hmBXT4yM5hLzsh0EhhgAEFRRyFisTO4vipBti2oa5GIsyTPqXmH1dFFFpURgYxn3UnU7Gb4JAG2f5POxme8Ef0xBgYnvF+7OEgDYpePDB5OIbvYYwlcn4ftEVpf78mXg348bADB/adC5pW2qoKCQkLMGjcmRp6nTq6yWBUpZQwQIKX4T0+wndHcVUkMEKGXVsmyqwjpsbhtFC15wTCG/Vlgo/9WXTcKEZdI0aEJBX2UiA4RoQTQCABQIiJjggdcqPBob0sZk8dxGah5wHPtDMdN0homCwhcqc7WVDTecEJWCSimolGKi0uc0DP1xpzangMswUcw0Hcf+0P8R6awTHe2KtHmVmRAz4FU/NFNc+6nyZp+J0+hU1vDUYsvv2FutL3YZBgCqImgZZg+Gl9siEy0n9/puv1kLSpdJ+Xzf7TdrzY5U2yITezC83IUB4Btz1pFljIr0VAAAAABJRU5ErkJggg==",
    "cpu:fg": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAACgklEQVR42p2Ty24URxSG/+qq6mm3Z4xFuDigcBEbIMLZIBCIh8BGsHVWBN6AR+ANEDvWSIhHGAkkhLIKjiIrlsDyXHybnpmevsxUd1fXn0Uw8oKN+ZdH+qT/HH0H+BqSkqTMx/37cadzEgAmw96dPOreBoA47pzMx/37JD2SEkdzONjf2lpyZsx82HvCwaCVDbof8qj3FweDVj7s/uHKCUf9zxcAoN1uq0PYA4As6q1ZM+7RJuR0yDLZI8sJ6XKWyR7ddEjWGa0ZHWRRb+2QFe12W926ceWs8OS68vV6aWavPKFKa8tCen4NkLWrlNAyEBW1np9bq8vqN7p6+c+/P+8jj/ornI1ImzI92H4IAEm0eZ1mvJpE3dU86q6ySlaS6N9rABDvfnlEm5KzEfOov6JCH+/N1DxRAV9IqVQ66i43mwufKmPgq69rVhWarSWkw84NOChblLSmeBr6eC8OD1nEO7S2fiCEkErr16WZnTNemQNAaMITejHoVIV5RLJWSr5pLJ4TAKAm+727QUM9V2EAm+U1nYOra85XetI8f2kKAOywKqpdkqzhebUKQxTx3jtT2GeeknQUCIVUQE3ie5H41hQ1KaQCBUIl6dT8qV8+ArhZxLuEoBJCSE9KkevZiSjaVACQZ9vzvpwTzjlJEFWaIlj8+SYAqGRn87QOF1Y8rSlq16iF+2cuCABgR7nG/wV+kvC0Biu3UbJa9rTPWbz3uJomb5X0g3tBw38J7cPkmW2dubieRJu/tpqnr6ZZBgmgEQRIs3hj4dTljfRg+5pq+EJ54qWzweB4IjlP+4H/uy2r5W8iHUtlm9Cace+oysd7JjPm/tbW0lEGP/DO8ij8H3VtBqvm3sUaAAAAAElFTkSuQmCC",
    "cpu:muted": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAC+ElEQVR42o1TS2hcZRg9//s+ci2Etsa6cNWNwbjuNEnpwlUNNIy5gYpUoVgSC0qL4G6YheBW0HaGLpqAFbx1rBY3ukmMmiII0mhxX9pYmdJa08yde//H102alULP9nA45/Cdj2EHRVGIOQDr/MEMC4/WGvm5+z8VnUOBuTA9d+aX9eLiKPEw/f3vm9fGx8dZnuceABgAUFEIluf+20ufjB3Ym/w1GJYLUOYy2fo7Rkig9RTV9sRIGnfubf/zwiv5e7dWWi15tN12rNVq8Xa7HX784vzJODYfSimed87DOQ+jFYQQGJRDCCFgtEJtXb8sh+9PzS8ut1otzlZWWtL0x54NHBtKio26ckucs9q6UEnJPYjIeZJCsSh4qEirk9a7l3nARLXv7t9c9sdmTGxuZ2kyWg/d+an5xWVP9Y0si0EIghjJPSMpeVv9dmR+cbksq06WJqMmNrdlf2yG/Xqtu7e2aGolL1RV/bpHuJkl6Y2qtgghAACUlJCCY1CVLwWPiTgyn9XWLWiFHntyhfUvu+TJNQEmtJTFMNCB7cFwGwBSKfcksbk1tHUOkBdM9hqvnWYAIH+48mlDC/lRpDX+LYPnCPA+UKrZwyNvvDsAgPWisNbdJ4B8APcjkcb1r7prtXcfcO5ZYIRECAFBRPgP6OjBblLBiYQQYISEexZ2ieu9LrnwPxWSKI043/TO5h7kJZe9Q82dCmvFx/uEMrNKSApVMB7hptYaVNtNlUQ7rhxSCrhg/4RnE0pJ+vlq521vq6ucQU9GUneVkix4ctNz72xsbT8cV0o0fXBNH1xTKtHcelS+eLi5+AcCrFKSRVJ3GfTk0w9JsAgEpY180zo/sTuk1VWERr5whzydFVwczLJkyRj9eWRUL42jr5/JRr6JjOrFkbmcZcmS4OIgeTrbyBfurK4iPPUz8dqeiGLT2bw3eO7Vt87cfaLhAMDy3BdFIY6l+/tlZWc5DYvJ46e2GPFzgYXTk8dPbQGDK2VlZ4+l+/vFjhgAHgM1BaDoUjY47AAAAABJRU5ErkJggg==",
    "info:accent": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAACXklEQVR42qVTP2gTcRh933d3OROFaFtrF/9QatXcpR3UNp1E0EUE6XCl/5aCuolIwa0eZ2cRcSm6SodGKAXn4tZEVLQmorVDRYcUY9qAJr3k7ve5JAXFdumb3/t43/e+R2jAdcGeBwUAr6+ejfW01noqgfQCQEyn98s/I8vnXryp/MslABCACBAX4Nuj9pTBdCcUxAORGgDoRBGNUK4refhoNjftAaqpIXHB8CBrTuJI2z59PsKUqgbqgS/hMxPaVwDwER43SRuP6jxZU5IpbgWDJ9If1+GC9IYNKZu8YOjUt/FbDXTMfcjgb2wAeFcYSj4/uJ+XWkxeIKC/4QL4MWrdP2DoU+WqP9Ax9ykjt7pMtKzWSyt2PwC0dOeyKHUZ9HjVLwydTsWj5tKvejB9eDZ/DyWnM745ZtfWh60ZAMg5iYg40ACgOGIvFkfsRQAQB1rOSUQAYH3Ymtkcs2slpzPOSov1mRobJvNTccEWrJDTCAGgtTt3aTHIXQYASiO0YIXigknjJxGNDcXRfham7ko9rAdU/UIeFNJppVwwABRXEncvGtYkAIgLRjqtyIMKItVvfqhCZu5i/A8vLzAAEPEVAl3HLmBSshIzNEOX6ElxwXCc7aEi+A5QeZvtOCwuWK9Fj5oaa0qpVeaw8soPVd1X6gZ5UHnkNbS3S0NyDBCjqc8jr5EHJaG6WQtVnVU1u2uMhc9nzuvQwrZTubc7xiiNg5XH7ezWRK8UhpKpnfYtDCVTWxO9Uh63s83D6s0urPnqWhvx/KEoL22OJXd+5UAyJV8NSqNHey/TXuv8Bzh2SREmeVz4AAAAAElFTkSuQmCC",
    "info:fg": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAB4klEQVR42qVTu24TQRQ9M0tsMEJRujRQAXUESGxEg4RCgfgMIB+ARLtS6nxAvsEfEdFFRi7XjUFyLK+d9ca7mfU+vDtrz6GwE1yYND7VaO7j3HvuvcAKjuPI2/ew3W5Qx/ZM+ccz5R9Tx/aw3W5s8gUAkBRLA2SuRk6ZBqqIfWahV2ahVxaxzzINVK5GjuNArseApCQpxj13v0jCC+qYpbo6Tce9A6X6e0r199Jx76BUV6fUMYskvBj33H2SgqQESQkAxTRozcuUsd+z8R/Efs+elymLadC6JQcAJNeDk3kxZeZ37aWhWycp89A7zEPvcFlltw4Amd+158WUyfXgBAAQRdFuEfs6CS7PAICuWyNpAUAWeudZ6J2v2Cy6bg0AkuDyrIh9HUXRLpLJ8MgUN8zU6PVKDwviTlzZbDatNbEtkjK9Gb4ys4jppP9RSsmXRZ5XjXnttxDCADA0y96yiffj84d339f6NUII89gSA12WCyGt53KzXD+X/1J8IvgF90AaI7oPG42d/IF+sWL5l5TwCMTr/iRltuDTWr1u0Sz+yEo++qXLsjJafxVCGHQ6FvCeqwzPBLBzF97pWEIIw6r6prWutHzSuneM2WTwNlOjNytxN49x60XaepW3PqZtz/kvWKPz13eu/pAAAAAASUVORK5CYII=",
    "info:muted": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAACw0lEQVR42qVTTWhUZxQ9977vm58YTTSGmoDVhboZqavmT1tiUSguWoRksKAb8ScKVYrQnX7zzM5SigujSVGLuojzpMb+6M4ErSYjKhqcjXZRMRgHG2MkJvPmvfddFzO2KNVNz+5e7rmXe+85hAqMMey6rgWAX3pNVePipR+VZkurACCWjN19/Oiv0S92ujNv1xIAiAgRkQDg6+eO7XeU8421tiaKbAkAHIdjzDwVhdEPbR1d3QDsa44yxjAA+e3koUUNC+vOMzsts77/vR8GZ1TADwGgqIMlcaU3J5OJzK1fj38+/vfERgAFYwyrTAYgIskN9F3QSjdNTE23rt20ewRvYhLAncH+nnN1NdXD9fNrLxBRs4ghAoAr2aMH51VX7Z+ceN66dsvekfsXD8eX554F11INzQCwOj+ee9C8QK/YsNcfPH24ZX5d7fCL6ZnuT9O7DtDNbG9NoOip7/sn2r/6uiubNbHOzlRElI6uZo9eBoBP0rs+E8k6npd30mm3NHT2yLG41lt1KPU869immFY6kUj8KMYwUCYDwJr8k3XjuLweAMq5VCTGcEypPq0c/ZLCZsWWVsz6fqCqqh+Q61oRIRHDRK79I/XBt41YZAHvkIhhoNNSOi1XsscfEYWREl7G+A8MDaGSpw2AbMN7wJblfjIe1/CLy8UY9jzvn6YEGSNg6nXseR6LMayccLFWygnJ/snJiG+UgjAoFovbyXUtkHfa21NS4XwogP53Xt4h17WlMNwRhFEwR1TuvW+8urL+Y4aKVt8bv/2uN6J8HCA30JcbvXRKBvt7Wt6172B/T8vopVOSG+jLlS1QUaKI0O8/ffdlw8K687Vzq4av/9z7hpRDbctSjsf3BWEw8nTy+UYRoUwm8//NxGWRkFRMZds6utxCYaxRJ2KtzLyHmffoRKy1UBhrbOvocgFYYwxXBuIVwJVx2lPkm1wAAAAASUVORK5CYII=",
    "keyboard:accent": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAACgUlEQVR42p1Tz0uUURQ99733fTPmb51RamNgi1Jn1m1E2+QmCRcDolirNi1atrIisH+gTVGiJP4AA6OlrmwXuglzJEEwN4XOTI6OpvPN995pMWrgJuyuDhfOuXDPOQAAPoPCBeeUI2eL1M0KVO+a7D+IulClTJX1a8a/ZABAmGrzs556G9XSHzr6AOAIaCVwJABAicA6Qkn5XlQLDkI3ESu5BybnS3e9p+/tBfaFdS4tohTBClLy1qEaALRCwZF1jjginXOUG/W+eZITTilQX88HNmicXh2mwbIPu9Q0kx5VxE7zzOp488zquCJ2mmbSoz7sEg2WG6fTT/OBDUB93RC0JLzZFLS26nURQH4gkarw1KfsYHsPAFQaNZ8fSDQUyVfaArMp9DjCE6E15U/SdkaSUfrFvrg9Lsm7reONvmTztQ/pHQAo46+7vN9yJ6ujXmeQjIq1FpAzKxjV4sXH1gu5oDK5P5RYaJ1byWT6O0Yy/R0jrXMrmf2hxEIuqEzGx9YLUS2eAATw139GDAkIqZwQxcXuLi0KJVEoLXZ3aSGKpHIEhBHDU545BTY8cAJw86iwEf+41budaquKTa89B4DtVFtV9eRa7+bdlro4wEx44OSEKpnBxEPQvQyVrtUMahTNj0tGoWgJfRIzSyCiBb9DByfhFSv+vnF2D6IeGaEYQMLLkyuHAA53B9tvkWiwIK1jWUKEpIgW/opNffsJALmBjpAUI9nB9tt1npnfK9kRkt/FSSFUDPW5CFsAxomhYrWIXK319HC+FPaYxoCLOYZvIlo9Diw8rUWMCHhOwANAASxBX0lpN7ATsRIXL1ymGAAU6kN5//nobDmbgv7fOv8BlSJDsD0jWZ8AAAAASUVORK5CYII=",
    "keyboard:fg": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAACb0lEQVR42p1Tu24TURA9c++uvX4lVljngSiQkhQ0+QQkGlKlRKJEQqki5Q8oEOELKECio0L7B0ll/gGkFJGcxHas9a5f2ZfXu/cOhbNRKhBMdaTROXPmnjsAAGYW+McqOAYAEJFm5grgG74P2H9iSilgGCUi8gCAmH+WYr/51ayUX6s8KxEIWmtIKaG1AgAIIaGUghBLo2XLQhxE36r29JCSaf+lVV85nc9uPzLwS5ESxKgQ05TBDQAgUMDETSYkYGgB+ay6uvJuHt7uIxr3j6NRLwWAxL3emc+6uwAQj2+eF64LPJ8NdxP3egcAolEvjcb9Y0MrpQCYjuNIbdAXzgCeXr3iau1H6Pf3AcCq1055erUWZelnMgiO4+xrrU0ACtG4dxT63YwHgxp7XoO5YwFAMLhYLxwUmLljsec1eDCohX43i8a9I3GXAsOyTGq1gnhm7aXh8Ky+ue0Fo+5JMOqe1De3vTQcnsUza49arQCWZRIRA4B4GCwzE7KFBokU7bYkpoyYMrTbEiRSZAvNzARmLmjGvYBSmoh4Mulc1Gr2geu69Q174z0AuK5b36jZB5NJp1kjYvY8XYw27mYL5LkOh5dbpI0bTsZI0xRZ4Bba4GSMOI4RDi8fI89v2WRBRGwAZBBRTltbEYAomQxe5FqvqTxjlRMV++WmSULIceXRk8Ey2n7OgGEIgXOrsVpOJv0PSqlL1ipIkjyXKMjLZ06SBAbReuhfv5VSPrVWVsvzYHa+/Mqj5qeSVX6zWCxMQwoiIoABFBJ3mJmRK82lUilbJOn3qj09pAch/PWYfAC2DQB2TkTJfcNxHPm/5/wbSWNsh1TRuTcAAAAASUVORK5CYII=",
    "keyboard:muted": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAACmklEQVR42p2Tv0tbYRSG3/N99978MsaqqehQOlqEDB0c2ou0i4GioBRDQXSpYhtpJ+lkWwX7D7Sg1QqC0KE3g7NOgrZFXdvNoXRQSIxGk9zc5Ob7Tgerk1DsmQ4vPM/0vgAA5rcC17wLhi6C39+cUDl7ZuT/AQZrSogGw7r76GkOAOiH41gFOvpkmuYTpbR1bmcIIaC1BoDLn4hAACzLRMXzVg+4ddwo0MmDaCQyWipX3inwT8EQAIe05oKCjgIANBcZ3MSgiiZoVaneiTZEXneUTz4LAjqLrlu7P/Rs2mC1JwV27VR6GYKyPanJlZ7U5AoEZe1UelkK7Bqs9uzU8zdF160R0ElbXz5OgvSHQ7Sa7civA4yYjyHVFD4uu9UkAETCgXVZcJtPTWQAwiFaku048sHihRACIEDFYl6QLHOwHg/1JYbTJ9l8rs0emtiwhyY2svlcW2I4fVKPh/rIMgdjMS9IgBICEADABLZcZdoDY8VAzkvsrC1t9I5M5bac+bktZ36ud2Qqt7O2tBHIeQl7YKxoucpkAgN/BQAQ9WvMzKSJNBFVN2dmJAE+Af7mzIwkoqom0sxMUb/GF9ylwLOkJiL2jcB+98B4P7riQTuVnrVT6Vl0xYPdA+P9vhHYJyL2LKkvOPrqLKY1qfdupSEWjFQapdYHoWAA1ZoPKc79SmsELBMVrwolRIdXDp2FQ6VTwfKlAYJBoHpydLQMoPw9s/BQadWslGal6+dNZcFKK5LAsf144hAAtjMLdRAM2s4s9jY2BNfPSu4cM36BUAR0/eoiCwOMKEncjobD08WSlzSa+MZmoZRfsizjVa1WN6UURJBXDwgMpTSb0vCLpfJqE7duXntMLQAiNxvrt+6lKpeh4zjyf+f8B54ZPQSedaBXAAAAAElFTkSuQmCC",
    "layout-dashboard:accent": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAACfUlEQVR42q2ST0hUURTGv3PufU9nnFLHNNKFIBThG6MgjFauokW0Kmgcdy2KFkG4i0yhggja1CZo1UqFgjZGuEtoFYhQaUVgbRL/vJkxHZ2Z9+69p4WODEWrOtvv8ON85/uAfxwCgLXsic5GbUZj51qdkPiakpGVz8uxGwkAFDy65TEfjawIE5RispWqvXHw+cKy3sFEd1OevpyvulkAKrJCbUnvvJTN9LolSSfVaH47nhcSsSCbVJSJNANAdhcgzWHVvmsfnz9VO60w1GdEbDoGU7Es0YHxj5matnwpeKYUHQcAvevEssCXMTAArH/v3g8DxcRGSEyzp/2Vocx1doiEnEsynyw7+VkHAAQgvBlgANjsWOOULxCRVAMaX2+b6FOC6LFhAYGhFeWtkdt1AFECqtDMjKk5WMsFVglS+ydmQwC9f0thB+Boo8nn/tVc7wsSYiI0tCU8VSzbJRkY0IXO8I5W3BM5EQYpj+GqRg+3T84taQAgxaNGxPeIDxtANEOKZfug9Uf6VbGrcC6d8G7my/F7EnIOznnMx6oUA0D2z1IAkLFefy+NweBamAvi+r21bGYiHMzM7VlYGQwutHj8pGSlXQTYXmRsDPV9g/P7q1QpKSJduNLT3HpocRMA8l+kEbRzggYABrJGyDmxVxnMW9b5aV89KlYrp4moRCBslJq4dTcldIW/PZGArdh97ZhceFoT8rnMQxFKiDhRpEz3+IdiTVvNBtus4NX3YHOfzxfDXPASIBagIZ30vPWKDY0QtSS0DnPBFAlVHcSltDpbMna6LkZ/JLbGV8xHjBPxmSgsR/dXInm7Y1HuaaIzMUCamWJxU87IMP7H/AIHfSqbCbTWAgAAAABJRU5ErkJggg==",
    "layout-dashboard:fg": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAACj0lEQVR42q1SPWgUYRB9Mzu3u7lsvFxiCFEk/iMqYiGKnRZiIVZapLYRC0HsRE2hggg2WlrZ2Qg2itilsBJEEERBMObnzpjc7V3ubvfudr/vGwtNooWVvm5+eMx7b4B/BAFAsjK3RcKBaTWmbK1VCfyiyc2n2WrjxoEDQK9Zvu4VZF/ey5RZPBK2ppteicZ3LAkAOPBtP4oupHH8FgTPZDkVRybOTlp91WuqhsMT093Gtw8AqXPWBsHAQZNlADAlAEBMpSSuv4lGtx1bO63XqBpP7YjJQf3mUlYc2XpwbdZamn1M4h0GAAEAqFpi9lWVAaDZ/LqJiDxlMaxqglLJT2rzl6GUWYULB8MjWbe3ukHwk4SAGQZOoN1OOBwKoOyiQeGXeZp8LAThQ2sMmAgsUndGb24QEHkK1yM6aX7Rxe3agmWmiDZtrQHY/7cUBADUaSuIoqOdlfmnYGJSCoqj417aWK6qqqRx5ZZXKOw0WaYes0fiO9tPrw6OTVYFAJgw7azxxff3GGNU/IL2VlfuFctbXqSN6pniyPi1NF5+TwRnnHOhL4dMxgAw9edTEP2yQ/21XhJXL3Xqi/nve52VuSdJff4dADAAtL4vnDP95nJSX9Skvqjajfv99vIXbVU2E2zHYxaN45KqsqoyiEMF5esesNCUs8apuosAcZKmfjQ8/CBtZMdB2vGEsNpqc6lcZmAGwO4/TQSAftL5PDS2/dFa3Y0r953aAU+hAMzw5GRjXcL3uZSEC7+n0A6HSuc7tcVnIGJSDcLyRKHXrNSMIRoojUsaV55Dte8A5xcHT/c77VcbEuBu2Cz3pSB7jTHq+UJpXL07+231NQDsErrDIqdMnpOIkLPmOTl7Ff8DPwChSlRAGQOoqQAAAABJRU5ErkJggg==",
    "layout-dashboard:muted": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAACpklEQVR42q2STUiUURSG33Pv/WY+R1PHn6iWQREhERRGVKSLaBG1SUNqF0EkBeEuMrUfiKBNUY79LFr1MxptinDlmBNRGEEUBRGtEtGZ0WlknG++e89pUWoFrepdnnM4PO97DvCPIgBI3729yotxj3UcZxbxtI455z5+lfru9QDylDvteXpdEFrRRFor5Yq2fLL1wPFJAwBswvMxv+pwvjD3GoC2lml5Q3yvy04N55WS5XV1PVPZmfcAhJmd70eajLMA0GF+YtTMFgqvdrR3bllAe/FwwBKkji3TdG62vK3tWNNCb+TetTueVhsBwACAUuRYEJHeXoU+IHWnthogrZWxjtgui8Uiz5IDJwhSFgH7UW9zUC7nFxcIAAJRqgUKKSCwrCIiAEuV9c3T+aD8Ierpq845gAhGq2wAOrO4gFg0Q0qtrWftT8rc2GC/I6Cqdd/RDID1f7vCjxBJvlVEo81jycQQkSgRRBvjtTozk58YGek1XmblOaPV6tA5IYL2jOawqLq2HzwyYQDAKtPDjiNGqzXOOTHGk9xs/lLYMPnEy6zY0xCvPpXJ5d+CwMLCnjYbyqYEAB2/PwURAEDevYss1NJD/cfSyUT469zog+v3xgb73yxaGL3fv7+6siJRDIJGEcH455d4+ejWl6LmZiq5OSgy48kbNZvaJwroA9KkfIiES2fUqsM6ZmY+SqTUfCmI1CyrvFIuzm0lreYIhPnQqVQKCi2Amf4jRAJQLAWfdnZ03lxoPB9KXIaTCqdEjILdcahzZtHC/etFpcn75Q+kUFXpt40lE49AUBBEG+vi3vRMLuNYUX28xqQHE48hCATCFb6/e75UGl4iCG23MyZijF5rnRVjDE1lZy9OSEMaAFQ2e8Fovcs6S0Ybcs49tuAu/A99B4TdQYw/QoCFAAAAAElFTkSuQmCC",
    "lock:accent": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAACP0lEQVR42n2TsU9TURTGv+/e+15fqWmkojHGBF0wKW0cGE2Mk4RZmrSP4Iabf4FDw+KqqyzKIEaYTQyjce1gtCqLUSNGqFBCKKXvvXuPQylQQE5y7nLP79xzvnMuccxEQBLyIywO5jTvAsCmleXhhY9NqUJxFu5oPE+D18P8zIDWj2MnGQDwFFsdax9dWPg814vpMeoALpU0CVkrFycvngvmnMOTdmSG25EZdsDTXDr1bK2cnyQhUippnCi9CiUAG2Hh09ZUcfH4/cZU4fnfyug3AShyWDkBQACiCm59v5l1sW06h+kh6xaBrAaAOrbtZcOykC+Mp3Pnr33YxiyE2G9FjrTSCAuuUclPHa9gM8yHjbBwIGCPMQKQgPtVKt7IpuWOtaQVNb5RGU07UHeFEuuEt40id6aLM1t70Tsurazss8B6WJzIGL7pWEfnpCWAT9Lrn5DEBKLAqIxWRCux40Mv68umK4TcTxx+7qpkLICX9gStOIiSZscSAAZTWrw93yREZo9KPOfewvEhgG4CiJjYSuPqq68bONuaANAoF+pUMnK4B4QA9ASgLEILwFP9wZgnVShCUgCTvkU6sKUz3q8BmIUcpdT+TAhITEC4BEt0Z3zCa7WYgFjHDgCD3kEyNuSl1crIUDpJYucrkZSWvk/TsdQ7GbU70DaBwvXYYfUwgch8yqh7Fv4fazwHB7KNvgQCw2QgkUD5ytcKsXUTXba7DPK7lM9nA30rsvDtfyTQAHyNaDty76+8rn8RgP8AkEYKRV9g6GoAAAAASUVORK5CYII=",
    "lock:fg": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAACJElEQVR42pVTPU8UURQ9982b3R1Ydtm4SCGG0ChR/4GJsZJQS60Vdv4BLWz9F8aW3obGxFhaYsSGAPuBsjswTOZjd97MOxY7kgWBxJO84uXde87Jue8KLoGkiAiDg4NWfaH+DACiQbQ9v7x8SlKJiMV1ICkAEPmdzSweDtLgKEmDoySLh4PY77yarrmq2QGAcNjZIMlRePwm7PcXwn5/YRQdvyUNw2FnY1K75VxB8E6RlHjY3UmDo63L7/FJ70Pkd/dIyrQLfcFWEDRFycPc8D25UwEapVJYxL79DOAlgqCJ+fmQJESEuiSSMpwgGnYIKIo8yqYdJCe93FoLabWCUlQBoC5Tt2fdvftea+6pNbkURbEW+T1PkDsAQOiC5BOtteSRvxkHZ19E5CdJmaR+3Fmv1Gc/FeORWGtjkhURcS+FbCDIvFptlo6LURSv1dt3thUAQOFFYcxhFts2yNVc28UZW22kftJM/aQ5Y6uNXNtFIVZHabpkxuMdEfv6PESI6CLPBs2luz5uxunkYx1+FyX3JtqlQ4G45Yicv6P693xzSSqIVAnk0wT/A05fzsdI0IgIARQ3NBsACH/vjx3t6HMCERjluLfD3m4791xjbcFbbF1Q8uVUHMdVTjLWbs1bsXnWm/qJ8tGtVp/bYu6XsrQAJVHjCwQ1eoICFK+i3GoFqcnXJ9bL9Q37+w9mWnOPTZpWrttXBcD1vCyJw6+N9soPkvIHAZ1aAcGB0PEAAAAASUVORK5CYII=",
    "lock:muted": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAACY0lEQVR42o1Sz0uUURQ95/s1jjMjJipBhbUpaBXkrh+4KRHapVJJ7UQo/AOixXxtahNYIGNKUCFCfFYEFoQQyTjVJqFFEW0i+kVkMaSNM/O9773bYhqbmSS68Hi89+4595x7H9EQIkKScn/m4qbO5vbDAPB17dv8kaGzeZG0RZ43tfncCJybnRj2XPeC1joBALZtF8pheO7A4Ompak4VY/0BBzZJyQbj/Vs2d0xBzJjSpS6lS10CudzR1jqZDcb7SUoQBHajcqTTaUtEmAsmXj67Oxk0vj+5c/V6bnbirYhQRFhnQUTo+z579mxv8XQ5L6JPtkpHsLL1gw0ALR+36TyWjwG8EbnxtoUX71Z835d1KyKybmUxyJhcMD7UqODp7cyJxSBjavplAYADgCTNo+mxXS3JZI8yhsawNxdk4gLaFZmijfCgbVt8fu/a8I/V1SzJNwBIAFiczfTFY7EHYahoRAoi4pF0GyakSIae6yYcx8ZaMezdPzAy71Qq8FSk9fuCpfamxMRVyS0g4UYrqwUCQEsqISiEjtMUJqIQIpCHEDMKoEIAESdU0fKhwdHv+HfkAWDhVuaVbXFntQcAKRboVsYzawEDZiP00tKUMzf3WdsWY4BEdR/pf8P3fak9/yYgjRhFUshBXdn/Xt3dI4qkaKPLAJ0aC1Ce7XY+nrnUnnJTKiqXJEol6io5qwUWk8bCmnaaYt6OSOlP6wSEuel53lFtkl+Kog1jLkWFdQRRzKUTQayYZXmuA6V0HwBQBCQh2ekru5tTiX1lFXkGBlZDe6p3MdcJfxbLuZ7jZ16LgL8ASCU0azz5uSsAAAAASUVORK5CYII=",
    "mic:accent": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAACX0lEQVR42nVTQUtUURT+zr3vvXmJU5OQE4aVoCQ9zUQoXM1sgqECF/FQnEW0SRChf5AMBP2B/kAbIdxWBK7cFAaCEs5kTlhSIKNjM844zDzfvafFzJvRnM7qnnvP+c53zncu4awRAN5+fM2OHHfeB4CCWX7f9/pnNXj7N7hp3PDzyTthyZVPIUPcBICa0hn2QuMXF1cPG0lNEHGqdiwmCWDooznToL6S74+WfH/UlKJXm7VZAhixmDyZcgpgo3uv4dN4xecv0YX0WnQhvXbk6bcAPwIAxE/3a5x0hhbTXoNiVTAsnq8X2P/GIYAEAFBq2W/LgF3IX5NOLwBoQIDAlIKmFDRAzZ533IEr7KLZhmDXlQCQN52JLktucKI/RIQag2Vr0iyJufb74VhHl21n8qYzUS/qSoFcjgCAGVEFhPEh6xHYgMZxoAoDFQ1YPWOrVQ2EmREFAORyJE4IWpZAFa4rGPgjBfUEchlC3BaEdaRdMkBVEMqtIcbjGsvLkAatW5LsXZlJ2Mp/aVrWk0JyaE0D50xJAx5zYldnEpcMaVeJ1uuKxHWd4jwEpaBz085Sh5R3tw6LVy/bdqTTsJ4rYnVQUS+KyioOnOedilIr3Qsb94KclgoM0hAzglAajFzIGsIY3izuz2UL+WfhkLg1GOEsEcoaYoa5tcHNQ4C4PXnjerdlvQpJ8aDgKQ2wiliGWVP6Xc7z5vrebP4IYs/8omBxAKA0NeIcJIc/HiSHv5emRpx2MW2N5yH46ZgJAHvTztLe9NBK/T5mtEum/4EAQG7LGWdSKtr/9XN9jc/S/gsdc/zI9vCjNQAAAABJRU5ErkJggg==",
    "mic:fg": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAACM0lEQVR42n1TTU9TQRQ9d15pSdMqSAyCQJCFGwiRlRo3blwRQoKJP8L4G+zGn8TOhaxMTLrAmNqgaSrYz7R9r4XOvI/2zXEBLVWKdzWTc+6ZufeeC9wMAQCWy7PBefMgOG8elMufZiexW4OkkBS223dMt1Gg75K+S+PVv7tu6e4In8xRf0scOSJCDf+dk0g+0oHZ0YHZcZKp1aRNvhURAkfOrQKFQksBgAieD3z9LTO/cpyZXzkemItDEXl9yXqJWwW2tt5ElwIqEKWSJBVJBeWkALkSl+FUAZJOp/JzFQAsqQBQRKyIWAAc8dpnJw9JjstQo4vpVPaz9xYKJFMgw0kSAEcEIavVdHZhoWg6lf3Ro2o8GiWLysZZAJFSKkFwMO44aWhtEsvLgbI2CyWLo7FelwD26TgBAEVLz3ESy5ddB5xE8glEfQUgcBIBwf7k7BUAhG5jm0PNXr2063v19Uh3oqBXP/a92kmkXWvc6lqvXtrlUDN0G9ujXBkfRGy/dfZxJp15an6cruHB3Fwmk3lPO4z72v0gzaiXfrx2NjDmS+b+6qtRzvgXJKXbON2I/G514HfbulXZy+fz6Wo1n9atyt7A77ZD49W6jdONK0eqf2ycUwDglYvrkXEPGfepO5VYd6oR4z4j4x565eL6JHfaLoyB8KK+6Xu1z6ZbK4UX9c1pnBtOFBFL5hTJmVR2qRDbWNvYtlPZpQLJBJm7rvv/W5lTJNV589cL3f79bGzpKfEHV1d19WDyl+UAAAAASUVORK5CYII=",
    "mic:muted": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAACkUlEQVR42m1STUhUYRQ99/veezNvTGcixaYwaeGmIUkKQjAYKcHaGAizKQhXgontija9eRC0qYUbSxe1DN6EiwoJDHyDoQwYKCVCKGWhmdMP2jjzHGfebfHURp27u9+953DO+S7hYBEAHntm+P3B8BUAcNa+j7R2mc7ObP/ybjEzgQipkf5KzvknVVU5BQD5rcLcRhHNl2Ld62AGEe2SiFIC245LAriwofZqmnLScXJNjpNr8mlqnR+FHgLYtuOyFLOHIJ3e7pmasznnQ0usd7ol1judyeZeE4nOMnb3EsRiZt4zxo4goTEbgtkQUpAP7O22tpqFsgSWZck3zx/WeQogmMFEpktkuuD/wb21Hh23LGvXhuDtJkzpjuqKw7OfRvp9ADYZLEuSlkTYnHo5GAj6QnNhSncAAFuWFHbNLHm2qdZ1ubLhcl8eghQAW8xMAOACWZehvXq/7LiuW8lEtQBg18xSaQYZKchBIiGY8UdR5LGd71JV5QwRZiKRCClSOAAyOyAlasMFAJV5RtNU/1hmpV3X1QeaVLsmhwen2WVdVZQGRXJ7dWalXdNC/vymMwMAURuuJ58NQWS649bAqK77z3+bXzwROhoKBfwV95hR/Jldu7+1pazVHQl+zTlO6kKsp20H41mIb1+hQLck+lvfUD+vkH76x+pS72p66VZQCTTW1wTnBSEDgW5mJsQ9CxIAzGSSAYgbN2//vtoWHQ7ovsZAwGdI6bur64fuVFVVXC8W3bHVX+udF6/1fQYgWk3TPXBVhmHshppKDEUmXjyemEg8WUglhiLldsqWYRhiampQBYBxa2D0nTWQ8nIaU8qB5f6HZDLJ4fBZ2HaUFj9WLoAx8jRxbjke/8JmGdn/AOC+GAkBoqSlAAAAAElFTkSuQmCC",
    "panel-left:accent": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAABjUlEQVR42tWSMW8TQRSEvzmfT4hYEYrtkobSsUSFBJULJDqaSEZyfgRUqY1LEAWI/0AkItFDA+7oQEBc5CfY5xCBTOTz3Q7F2dhCNISKaXa0+3Z23uyDf4QMotuqnlV1vxJFN+YhAAgrIEcRENb1TqTt3H67s/BTjkaLWOBprAc7l5PH01n2WahAbscVxXnBxwAS2Mt1YVSvJY/SWRaa8CQGKODW9Ef2qXF4fB0g3W+/KIKvNQ6/3PyT7Umv/Rqxx0pAYoFV9PtED4H0xJeQEveJgHUXo1ZMa5SnJ/4mqLM8LHsGDQYEDQhlNFDyck8DAuNmyU0MeFPgr2CVly8ssIn/VEBGKx6vcgH8skulO+4oJRWW3OnEx6NJ5E4zvFvWu4tTkav8uaWAFSNX7h1RwJBxr32OmGs4zH97PC8HSdvG2YYDv69vJXuT/d03WN+RbwttTXq7r9DSnwDLQK1Rq95JZ9lBaQlE7mdns8xJpLt54IqtD4ggcfXXmFmWII44P51lB19P58/NOosL4yc00Kp4zLbbqwAAAABJRU5ErkJggg==",
    "panel-left:fg": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAABj0lEQVR42tWTv4pTURDGf9/JvcHEJUhEUGJhk87WBxDBzsbCx1gr65BSsRB8BwuLbay0iZVsqeg+QRIs8mcX994Nyb33fBa5wSDY7FZOM4dh5jdzznwHrmiyLThJ12fdw9BoPNhsNiAJOyKFAMRdtu20mXaqyqPWjdtvgCKR5IvF5Hmre+fV6nT6XaIC7qfNNCmK4qstSTaWEC6LUu1u72W+nMaDm3dfA5DNxkf5YvJt1yhbTt5dLKfH/xr7fDH+mM3HXwDC9iIU4MqDQbAdMNdsmraD7aT2wf7RtAdB0b8kmnsACZCGwygpAq7DEYiS6vgsSsOIlLjOCZd6em+LLw/Ys/8VILQ7JjuFIWy/b8At5Uu0VekogZNgjyKfAe4ltp3Px6W2m6sBUgI0pGcVQDafrCyvpYflX73LWkgdzOYPAI7b3d7TfDH5JDiP9iOh69lsfBSCiNGEoO2scNDu9h7n8/GLvc9Euj77eaik8aQqylaMziWicQcDgoCMRJomq6KsPkxm2dt+v7+56hL4Deu0zrSkSHPHAAAAAElFTkSuQmCC",
    "panel-left:muted": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAABpklEQVR42tWSvWpUURSFv3XuiQhKUDNDgmBjq2AlKCgkCHY2wcw7pNEq9eSWioUixjewuAP22ozEEewU5b5CNJkZRVMEM/eeZTGZ8QcbTeWqdrH59t5rbTikZFBZFDNfsuGtLMSL1WiEhYAkFH7pth1jnE3J3dl08v65VmsUBe6Fwe35U3N3twef3luqBedjlsVRXb8VlpFly5KrutJCs3HnQ3+YBPciAInL28PP766srF4A6BUbT+qqPnu1tXrpT2u/LB4/Q15mCiCMnFy32+2wvg6vOj5qdMRuB14QWCSxDuUKsdOhSvhrhuYAwoETQijP8yTlaWwNSHlikSTlSXme+n1SnucpQLTtH4C/lMGTOhw2xv8UINCkHsdoGeyiKLJmsxQDJFvdbjuWJaHbbadJf1EUTgyqTNIUIBwJylo3W/X4kR7tGX1bWsqr34ZXB480a7w/BRi/XmjMLfc6G8+xdi1fEzq2WWw8DYJkCBpvajh+er5xfWtnsAYQDSppPNjuDx2zeKOq0wnZbyyS4Iw9OVhGYiaGvY87g7Xdrf2H/smLf9Z3sCPHut87MisAAAAASUVORK5CYII=",
    "refresh-cw:accent": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAACoUlEQVR42nVTPUyTURQ9973vK39VoAWEYIySINJSMSEsmsikMWHl46doXAwDm4MbSenioFF2jIOBVOAbHJSQSEz8SZhkEVqCMZEY+bMt1gS08H3vXYe2CAbO+O7Nufeecx5wAAwQW5bEMeAIBEcgDr7RfpFBRGAA2AqHQkUC4V2tG0gICOYVFrArxhY/AkAqHBwixq7/efwh5ScLAvRXK1DrL5YjzOjRmlcVIwUAJHCm3JS+rOL3v7LuLY8hnhDx2apYvMkorLSWuFR9skS9MYQIbLvqelVscfbg6lvLrc0lRTzm9cgPmnlTAesAIJCwiKLQhumMGFI0pf64V6rGF2cL905ZkECHYOnW7zqY0OBTFSVmOwAXAATZtkr3NgcrTaM/s7PXdXoyPscDbSZFoYcBdNtQyS+b1WBMM/F9lznjuHoHQHpfyWRf8PFWuGUVAHIT/4lbwPrNizV8u7UiEw5V8mDAy/keyhO8I6Jaf+NiM4IgWNAFR45Csi94TxDIH4s/MHJC4JVmBkWhj80Ag2BD2DZARHeYkQSQI/Cdjz9CMlCaCYcqy03BG4o9deOffhwKDAFTVk6TdB9OaPB0fjiQ/hwcc3aMTQd66aerUqZWqz/6L9QBQCRvMw+0Gd021JoVuGFKqhOsn+4TMMgxTVlqEFULYAiEzm9lZSm2LDmcAHEEgkbnne89wcs+rzmzq/UL/8RSnC1LGvkL1XbW3RBEZAh0qz35sq1uXtHo/L4mqd6Wa95i+dpROqEdHpyyLImAzZTP9lvNqFba7fR6zGfFUl797eitPa3jBLApqQGgeiJMprPq7jk7sREBRBTQRu4EnjFAsmZyeQVAR7I/2G6CukwpGjWDBDDnaMR8sYWFgi7Roxw76rseqluW5P9C9hdtWjB2FebGGwAAAABJRU5ErkJggg==",
    "refresh-cw:fg": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAACcklEQVR42o1Ty2pTURRd+9ykraWFVvukUvBVB8WRFEQRB1Jx6MCROOwvCA6E0mmF+gWCE7Wm4EgQcWIdONBSENtRK33kJjdp7k3ifSS5z+UgSZsWFTecyTnstddeax2go0gKSQ1/KZKKpOq8S3U2iwgBxE65cKWnO/UgCoLzogCB2hVqKyKyBgC1sv4EhN975uxT1WyeVyLC4s7GWOCar9Mp+R4FwcMkjqfiKJ6K42Qu3d/zLfSs1XLu52Qc8ybBuWO0bDs/HHjlzcS3WTdzsyep+44xHdar675d2GtUjK+uqX8CAAVARCRRjfiZaF2XnVLxxqmhiY9t4EwmowFQoZ9MxI36cpJwtHtgeEaE0eEE3zKmGdn0Cjv3WhPTADA/P99c8WB33LX0sFExItfcLzC0Xc/MvjkEcC19qVbJ5ZrNGQ2AnHTAMbZHyMpAtbo3SLKPpBy5QF5lQrdtEUmIHMfoH7940DHwkYIIgMUUACiRd2iKkfwjAwJAraysAOAcyRKAxU4n+pr0KgOOsT3yBwxprYdaWc+7lr50pIGZfRmHtuea+4VGJR+5lh7yYHf8mJAtYav5rbuhc0DfMqaPBCplX5Ax69V83Kgaj11z787a2lqapNY6CgB+FbeuR75L19LftkCbsXes7PPAMw3fLhYCz1r3HWP6ZObrZm428W36bnnTLe6MMZPRSCrVTJNcCLxauebVrpF0unr7Nhp2seSa2c+epa827GJWurQPURgsV0v5232j5wrY3KSIJCkAYML3KqVpgyOTuwBuedX8jBJ1P51OXQIhStO+JH70quv00I+2LrKwkPzXdz3xrrUD1K7fxre1ibjDkLMAAAAASUVORK5CYII=",
    "refresh-cw:muted": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAC50lEQVR42nWTT2yURRjGn/ed2aW7ZcWmdAV6MSRotHoSLpZKE/6EBGNI2P2IGkkMBNpejAe5aDL7XTyUIOGyZU0aYokE5oOQKITEhkRd2oPZ6MFUjV64NBTdQrWl++fbmdcDrC4QntNkkncy8/x+A3RERMhaq/CUiDFsjOHOPd05TEQCwM3a0qvJNeqdRtzazEQA0S1mH9H+kQoAzFw684kAje25kRMaAIwxTET+6tnxDRt6e0+1nDvYjFvzXqTqRcBEu9Kp1PHKV5Pf37u3/J73fogIzwM4oY0xXCgAOwcm+7pTdEMr9XItbu4Zyo1Ot29njOFdr/S/1J1KnMtk0mXx/o4TuQ0AXBgYIKLQQxqnkkn9YrW6NDh0YHRaxLCIYWvzanh4mAlxf73evCAiz/X0rNsGkRYAMAWBK0efD6zLdL9brS7ldh76YLZSKSWIQl8oAEEQOb77ex+Er4Hl09i5pVq9cR+MRQAgACjb4mfMfHAwN9JvrVVBEHgA0tn2zFQxm86kmiurNXph0/o4O5y/T0TykAK9JiIrYgwjD4gIiOgRhIOHxv5sr29eKn70R3SGAIxrACCWqwBAYegRPsUBEQIijqIIEDoCkr8AjDMADB4YPbmld/1E+ctiz09Xzj47M1XMPn4AESGKHnQCICOCHwCAH4px7vbq6h1J4Neab1Sli+a/u1za2EYIAJVKSQdB4KanTu9NJPRGkJ78z0QviFNda9Kr9UaXED4GuR9/q3K1rbUYw7T1WHxj6vTr2WzP9b+XV64M5cfmxFrVVtn9s7yywESktQqco6+PHp13RMd8+wllO7H7mbXpbxrN1i+x+DFr86owNycEADejiW+d+D7veN/atP4imUi+UavX78YtPwcS0VptJlC/VuriwuLih2++f3zBGMNhGHoNAAK6rkipHW+P3AKwY+ZyaRsT5bTmLSIgxWq25d35rW8d/rndSxiG/glUxhiWx75rZ6y16gHO//Mv0m9URyUmnqkAAAAASUVORK5CYII=",
    "shield-check:accent": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAACqElEQVR42m2TzWuUVxTGf+fe950PM0mQJBJabDeBkvkgYsRdHYoEWmjqaqyZEQIq3WSjq2yEiQtRN4L/gK7SpmYjRepCKLgKlGY3FUy7ihB0JhMm1Uwm77zvPV3MTL7wLs99nnPPfZ7nQPdoGaP5vKflvNer1Uq5i7VS7uIBJu91MJheTfjEqf3wVX9s0L834HtzANtB9LAdCxZGHr/5cBwrCiKg9R8zp+MxOxVE0XnPmIIR+lsR8wo7ScMjB7uBc08T1v65F0Qvh379+62CiIJQSPt1X1YHY172YxCtI/osjMIHI0tvNgDWCxOf9/tuHvRSKma/2A7CylBbJ1l+3QZgszQ20CjltFZMzx0eTwsFq/kDTQBqV9JzjVJON0tjAwAegMathi1VUdME0O8nTzCZCmDZyTJRpZBODVvTN7pUeS+Y3VBVNWF1v0FXTUGdByDPV5s8P3j1dNz+ETi3DUypIWY62nGkAYATYwDqxexdgH+2Wg8yw8lF68nZdku+6/wLVQF3fAIA03XXwYnhPv9m2nJDIPnfnvt6dKmy0rWtnfCEnRop4KMBCKqpCAiciqdlzMjPlVv1neC+J9JsBO1zo79UVnT2y4SWMWokGTgNTsW9TibK3VRtFrNr1ZnMCwD9adIHKIAFeFrA9mrVmcyLWjG7ts/t2VQtZq67a2d04/L4BYC1b8fiCqL5vPdXl7xxefyCu3ZGq8XMdaDDVRAtYxSkcTW70pyd0K2ZzPTxyG7NZKabsxPauJpdOcyRjrDIQhkpvR4b+iyRXOyLe1Pbu+HvQSS3cSoxXxcGk/70h73w5bvWbmkx/W994Q4qoPvL1NuJTjLTs3Gx8wjjVoTI6XqoeufkYuUJoIexR7bx8AXAVjF3ybNiV9dP/vbNq1ehdCw+gvkfKd0ofrMbmjMAAAAASUVORK5CYII=",
    "shield-check:fg": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAACaklEQVR42n1TS2sTYRQ9dzJJk/QFlmqxLVrwD1jEnd2ULlwUQehasO660ZXLrARduKj4F9xkKUihglkGpLsGiwGridN00slzMpNvMjPJcTFJrG3x7u7jnHvv+e4HDI3MaCR1kvoopprGumoa639rojyZ0fA/s6yjaa9tvic9kh5Vq/rWso6mr6oVkiIi7NaN5UQ6ueGr3n09Ht+CFpsOVPclBG48mdrloK/6QZBNpJJf/a73OT239JukgKSQhYTbMA4Z2lSt05JqmbuuVbo56uKWvy96bfOdap2WGHboNoxDspAgKdFutdpMr23StYyd8+ORjJ3XBAA6lrHTa5tkrTYDANqoMgxDUtCN3JP0EEgRCauFwlTH/HEDAESgwjAkSALAmF1EhENfZLF7vuvM8vyXfui3AWyIICEiMsr9M55goAGAWzdeAcBJ3Xhze/HOB0h8NQzCh+PFCGAw4CWC8e5AevLa4vNb8cQzQFLKbjyYXVjJR3AJJtJJuJ3OFAAn0sD3+wR8iOgktam5pRfd+slrTde7qtm6N7uwkid/JklqJFJBz/cnryc7AIBMJroqp2YUO1ZpbzhkHACyW1sxAMhmszHyIB69QmnPqZWLYyyZ0yOC8japaFeO1wCgWCxORDdCnQcR2K4cr5GKTq28HTXK6SAh0WgUz67mQ9Wi2zA2L+riNozNULXo2dX8kFgjISNdJcOMZleK8z2nvk/2qWzzk3Nm3HXOfq32bPMj2WfPqe/bleJ8Jvp4ggtXNw44DeNJ4Jx9Cx2LA1Wn71gl1Tx9CkQdL4GvIgEAzzYfBW7tcS4X6QSRSzV/ABDGsSUZoEcFAAAAAElFTkSuQmCC",
    "shield-check:muted": "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAC4klEQVR42m1TTWgTYRB98+1mkzRpo43Vg3/gRURPGlSw1gQpqFAVYQ9axItQtRb01IuwyUG0B//A/qHQg4qwFasF60HrtlStlaoXc/EkVfylv2mSZne/HQ9NqlbnOPNmeLx5j1AswzBEPA4BxJFIJFwAeNHdsRsAdugn+gHAsiwVGMDAALxUKuUBAOE/9fzmzXKlUl6oCIcaAWA6k73sKUqy+uDxzGIsMTMREQ/ebV0dDPprbcfe6lNVXVGU8rmC3czM2YBfu+Z5Xt5xXVPzaa/z+cKTXYcbPzEzETNTurvbN0Xjb8pDZZuy+bkxEB54c3ZL9ZGmLwDw1Ly0MiTCzUw4EAoG1mSyufdLOLplo647BACv+m5V8Fx+2pXu6Z36qdYSPdM0laqqNCUSKbfUG+pua1QV9ToFgpHt+47OCABw7QJLKVkw5wBgtLezzLIsNZ1OcyKRcs3rRvjpw6srAAAe8lJKdu0CA4C6IAYRSY9VAIjtb8j9KdTalaueOQV3GkAtCaERgbg4U/9SlBQBAENm+3kA+Pj1W8v6tavvaJq62XbcvQDAzAwQHLuC/znw+xDKViyrPKNp6nESFJyazOyM1zcNF//m+DUNTuFHGMCsAICAkJIBG0QqG4ao1k+e/f5z4qKqKLmpbC4Wr28atqyuABuGABC0XcdeGqnILDhwnnbbh0Gz9TEAjI52+gBA13Wl9I1Sb9BsfTxktn0o7Yo4IOaJc0s0EtnTf/tKTSzW4PT1XfObpulZlqGum5wUsViD03/7Sk00EtkDcAsAlHbJMAzBYBrpuTH87lEXv7zXUbdYl5f3OurePerikZ4bwwymInOiorKUTCZp25rK6PKq0J3ycKh2cmqmT0p5zpWSNE1LRpdE6mZmZ5/8+JmtHxmbGE8mk0xEvBCmUibm3dZ5zO9TmgHeIISA9Lwx1/NSOw41dBU/uYD9K41/DgDg1f32A0JRlezbz72J1LydF2N+AeYfXIwQkFhNAAAAAElFTkSuQmCC",
}

DISPLAY = "Space Grotesk"
BODY = "Inter"
SEMIBOLD = "Inter SemiBold"
MONO = "JetBrains Mono"

# (label, spec, key env, base URL or None) — #2903 #759 #420 #169
PROVIDER_PRESETS = [
    ("Offline demo (no key, fake screen)", "fake:demo", None, None),
    ("OpenRouter — Claude Haiku", "openrouter:anthropic/claude-haiku-5.5", "OPENROUTER_API_KEY", None),
    ("Google Gemini Flash-Lite", "gemini:gemini-3.1-flash-lite", "GEMINI_API_KEY", None),
    ("Gemini Computer Use", "gemini-computer-use:", "GEMINI_API_KEY", None),
    ("DeepSeek", "deepseek:", "DEEPSEEK_API_KEY", None),
    ("OpenAI (type your model after openai:)", "openai:", "OPENAI_API_KEY", None),
    ("Anthropic (type your model after anthropic:)", "anthropic:", "ANTHROPIC_API_KEY", None),
    ("Ollama on this computer (type your model)", "ollama:", None, None),
    ("LM Studio on this computer", "lmstudio:", None, "http://localhost:1234/v1"),
    ("0G Private Computer", "openai-compatible:", "OPENAI_COMPATIBLE_API_KEY", "https://router-api.0g.ai/v1"),
    ("LLMTR", "openai-compatible:", "OPENAI_COMPATIBLE_API_KEY", "https://llmtr.com/v1"),
    ("Custom OpenAI-compatible (gateway…)", "openai-compatible:", "OPENAI_COMPATIBLE_API_KEY", None),
    ("Custom vendor:model", "", None, None),
]
LOCAL_VENDORS = {"fake", "ollama", "lmstudio", "vllm"}
HOSTED_KEY_ENVS = ["OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY",
                   "GOOGLE_API_KEY", "OPENROUTER_API_KEY", "DEEPSEEK_API_KEY"]
TERMINAL_APPS = {"terminal", "gnome-terminal", "konsole", "xterm", "kitty",
                 "alacritty", "wezterm", "tilix", "pantheon-terminal"}
# #2106 #1994 i18n scaffold: nav + status strings
STRINGS = {
    "en": {"general": "General", "voice": "Voice", "models": "Models", "safety": "Safety",
           "shortcuts": "Shortcuts", "privacy": "Privacy", "about": "About", "ready": "Ready"},
    "zh-CN": {"general": "通用", "voice": "语音", "models": "模型", "safety": "安全",
              "shortcuts": "快捷键", "privacy": "隐私", "about": "关于", "ready": "就绪"},
    "it": {"general": "Generale", "voice": "Voce", "models": "Modelli", "safety": "Sicurezza",
           "shortcuts": "Scorciatoie", "privacy": "Privacy", "about": "Informazioni", "ready": "Pronto"},
}

KEY_ENV_BY_VENDOR = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "google": "GEMINI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "openai-compatible": "OPENAI_COMPATIBLE_API_KEY",
    "lmstudio": "OPENAI_COMPATIBLE_API_KEY",
    "vllm": "OPENAI_COMPATIBLE_API_KEY",
}

MODES = [
    ("dry-run", "Dry-run", "Plans on your real screen, clicks nothing. Safest."),
    ("guide", "Guide", "Explains and points, never acts."),
    ("background", "Background", "Acts inside one app you name, pointer stays put. On Linux it acts on elements only — pointer/key steps stop the task (upstream #2867)."),
]

SUGGESTIONS = [
    "Open Files and show my Downloads",
    "Summarize what is on my screen",
    "Find and open the Settings app",
]


def register_bundled_fonts():
    """Register fonts/ with fontconfig so Tk sees them on any machine."""
    fonts_dir = Path(__file__).resolve().parent / "fonts"
    if not fonts_dir.is_dir():
        return
    try:
        import ctypes
        fc = ctypes.CDLL("libfontconfig.so.1")
        fc.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        for font_file in sorted(fonts_dir.glob("*.ttf")):
            fc.FcConfigAppFontAddFile(None, str(font_file).encode())
    except Exception:
        pass


def find_upstream() -> Path | None:
    candidates = []
    env = os.environ.get("FREEFALL_UPSTREAM")
    if env:
        candidates.append(Path(env))
    here = Path(__file__).resolve()
    candidates += [
        here.parent.parent / "freefall-upstream",
        here.parent / "freefall-upstream",
        here.parent.parent / "upstream-extract" / "squashfs-root",
        Path.cwd() / "upstream-extract" / "squashfs-root",
    ]
    for cand in candidates:
        if (cand / "usr" / "bin" / "freefall-linux").exists() and (cand / "python" / "bin" / "python3").exists():
            return cand
    return None


def settings_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "freefall-gui" / "settings.json"



def rounded_rect(canvas, x1, y1, x2, y2, r, **kw):
    points = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
              x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return canvas.create_polygon(points, smooth=True, **kw)




class PillButton(tk.Canvas):
    def __init__(self, parent, text, command, width=150, height=48, style="gradient",
                 font=(SEMIBOLD, 12), bg=BG, fg="white"):
        super().__init__(parent, width=width, height=height, bg=bg,
                         highlightthickness=0, cursor="hand2")
        self._text, self._command = text, command
        self._bw, self._bh = width, height
        self._style, self._font, self._fg = style, font, fg
        self._state = "normal"
        self._hover = False
        self._focused = False
        self._pressed = False
        self.configure(takefocus=1, highlightthickness=0)
        self.bind("<FocusIn>", lambda _e: self._set_focus(True))
        self.bind("<FocusOut>", lambda _e: self._set_focus(False))
        self.bind("<ButtonPress-1>", lambda _e: self._set_pressed(True))
        self.bind("<ButtonRelease-1>", lambda _e: self._set_pressed(False))
        self.bind("<Button-1>", self._click)
        self.bind("<Return>", self._click)
        self.bind("<space>", self._click)
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self._draw()

    def _set_hover(self, on):
        self._hover = on
        self._draw()

    def _set_focus(self, on):
        self._focused = on
        self._draw()

    def _set_pressed(self, on):
        self._pressed = on
        self._draw()

    def _click(self, _event):
        if self._state == "normal" and self._command:
            self._command()

    def configure(self, **kw):
        if "state" in kw:
            self._state = kw.pop("state")
            super().configure(cursor="hand2" if self._state == "normal" else "arrow")
        if "text" in kw:
            self._text = kw.pop("text")
        if kw:
            super().configure(**kw)
        self._draw()

    def _draw(self):
        self.delete("all")
        w, h, r = self._bw, self._bh, self._bh // 2
        disabled = self._state != "normal"
        if self._style == "gradient":  # primary: solid brand orange, no gradient
            fill = "#e8d9cb" if disabled else ("#9a3408" if self._pressed else
                   ACCENT if self._hover else ACCENT_DARK)
            rounded_rect(self, 1, 1, w - 1, h - 1, r, fill=fill, outline="")
            fg = "#8a7663" if disabled else "white"
        elif self._style == "soft":  # secondary: neutral warm, accent only on hover
            fill = "#f1e9df" if disabled else ("#ffe0c7" if self._hover else "#f7efe6")
            rounded_rect(self, 1, 1, w - 1, h - 1, r, fill=fill, outline="")
            fg = "#8a7663" if disabled else INK
        elif self._style == "text":  # quiet text-button, no fill
            if self._hover and not disabled:
                rounded_rect(self, 1, 1, w - 1, h - 1, r, fill="#f7efe6", outline="")
            fg = "#a08b76" if disabled else self._fg
        elif self._style == "sidebar":
            fill = "#2b2019" if self._hover else SIDEBAR_CARD
            rounded_rect(self, 1, 1, w - 1, h - 1, r, fill=fill,
                         outline="#4a382a", width=1)
            fg = "#f0e4d6"
        else:
            fill = "#efe7dc" if disabled else ("#fff6ee" if self._hover else "#ffffff")
            rounded_rect(self, 1, 1, w - 1, h - 1, r, fill=fill,
                         outline=BORDER if not disabled else "#e3d5c3", width=1)
            fg = "#8a7663" if disabled else self._fg
        self.create_text(w / 2, h / 2 + 1, text=self._text, fill=fg, font=self._font)
        if self._focused and not disabled:  # 2px focus ring, never removed
            rounded_rect(self, 2, 2, w - 2, h - 2, r - 2, fill="",
                         outline=ACCENT_DARK, width=2)


class SegmentedControl(tk.Canvas):
    """Compact mode picker: one quiet track, selected segment is a white pill."""
    def __init__(self, parent, options, command, width=336, height=40, bg=BG):
        super().__init__(parent, width=width, height=height, bg=bg,
                         highlightthickness=0, cursor="hand2", takefocus=1)
        self._opts, self._command = options, command
        self._bw, self._bh, self._sel, self._hover = width, height, options[0][0], None
        self.bind("<Button-1>", self._click)
        self.bind("<Motion>", lambda e: self._set_hover(self._at(e.x)))
        self.bind("<Leave>", lambda _e: self._set_hover(None))
        self.bind("<Left>", lambda _e: self._step(-1))
        self.bind("<Right>", lambda _e: self._step(1))
        self.bind("<FocusIn>", lambda _e: self._draw(True))
        self.bind("<FocusOut>", lambda _e: self._draw(False))
        self._draw()
    def _at(self, x):
        i = min(len(self._opts) - 1, max(0, int(x / (self._bw / len(self._opts)))))
        return self._opts[i][0]
    def _click(self, e):
        self.focus_set(); self._command(self._at(e.x))
    def _step(self, d):
        vals = [v for v, _ in self._opts]
        self._command(vals[(vals.index(self._sel) + d) % len(vals)])
    def _set_hover(self, v):
        self._hover = v; self._draw()
    def set_selected(self, v):
        self._sel = v; self._draw()
    def _draw(self, focused=False):
        self.delete("all")
        w, h, n = self._bw, self._bh, len(self._opts)
        rounded_rect(self, 0, 0, w, h, h // 2, fill="#f0e7da", outline="")
        seg = w / n
        for i, (val, label) in enumerate(self._opts):
            x = i * seg
            if val == self._sel:
                rounded_rect(self, x + 3, 3, x + seg - 3, h - 3, (h - 6) // 2,
                             fill=CARD, outline=BORDER, width=1)
                fg, font = INK, (SEMIBOLD, 10)
            else:
                fg = INK if val == self._hover else MUTED
                font = (BODY, 10)
            self.create_text(x + seg / 2, h / 2 + 1, text=label, fill=fg, font=font)
        if focused:
            rounded_rect(self, 1, 1, w - 1, h - 1, h // 2 - 1, fill="",
                         outline=ACCENT_DARK, width=2)


class ModeCard(tk.Canvas):

    def __init__(self, parent, value, label, hint, command, width=224, height=64, bg=SIDEBAR):
        super().__init__(parent, width=width, height=height, bg=bg,
                         highlightthickness=0, cursor="hand2")
        self._value, self._label, self._hint = value, label, hint
        self._command, self._bw, self._bh = command, width, height
        self.selected = False
        self._hover = False
        self._focused = False
        self.configure(takefocus=1, highlightthickness=0)
        self.bind("<FocusIn>", lambda _e: self._set_focus(True))
        self.bind("<FocusOut>", lambda _e: self._set_focus(False))
        self.bind("<Button-1>", lambda _e: command(value))
        self.bind("<Return>", lambda _e: command(value))
        self.bind("<space>", lambda _e: command(value))
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self._draw()

    def _set_hover(self, on):
        self._hover = on
        self._draw()

    def _set_focus(self, on):
        self._focused = on
        self._draw()

    def set_selected(self, on):
        self.selected = on
        self._draw()

    def _draw(self):
        self.delete("all")
        w, h = self._bw, self._bh
        if self.selected:
            rounded_rect(self, 1, 1, w - 1, h - 1, R_CARD, fill=ACCENT_SOFT,
                         outline=ACCENT, width=1)
            title_fg, hint_fg, icon_fg = INK, MUTED, ACCENT_DARK
        else:  # inactive stays light and quiet; accent means selected only
            fill = "#fff6ee" if self._hover else CARD
            rounded_rect(self, 1, 1, w - 1, h - 1, R_CARD, fill=fill, outline=BORDER, width=1)
            title_fg, hint_fg, icon_fg = INK, MUTED, ACCENT_DARK
        cx, cy = 24, h / 2  # drawn icons, no unicode glyphs
        if self._value == "dry-run":  # half-filled circle: plan, don't act
            self.create_oval(cx - 8, cy - 8, cx + 8, cy + 8, outline=icon_fg, width=2)
            self.create_arc(cx - 8, cy - 8, cx + 8, cy + 8, start=90, extent=180,
                            fill=icon_fg, outline="")
        elif self._value == "guide":  # target: point, don't click
            self.create_oval(cx - 8, cy - 8, cx + 8, cy + 8, outline=icon_fg, width=2)
            self.create_oval(cx - 2.5, cy - 2.5, cx + 2.5, cy + 2.5, fill=icon_fg, outline="")
        else:  # background: one app window
            rounded_rect(self, cx - 8, cy - 7, cx + 8, cy + 7, 3, outline=icon_fg, width=2, fill="")
            self.create_line(cx - 8, cy - 2, cx + 8, cy - 2, fill=icon_fg, width=2)
        self.create_text(42, 22, text=self._label, fill=title_fg,
                         font=(SEMIBOLD, 12), anchor="w")
        self.create_text(42, 43, text=self._hint, fill=hint_fg,
                         font=(BODY, 9), anchor="w", width=w - 54)
        if self._focused:
            rounded_rect(self, 2, 2, w - 2, h - 2, R_CARD - 2, fill="",
                         outline=ACCENT_DARK, width=2)


def deep_link_command(argv):
    """#156: freefall://run?command=... or --command TEXT -> prefill text."""
    for i, a in enumerate(argv):
        if a == "--command" and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith("freefall://"):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(a).query)
            if q.get("command"):
                return q["command"][0]
    return None


class FreefallGUI(tk.Tk):
    def __init__(self):
        register_bundled_fonts()
        super().__init__()
        self.title("Freefall")
        self.geometry("1040x860")
        self.minsize(880, 620)
        self.configure(bg=BG)
        self.upstream = find_upstream()
        self.brain_proc = None
        self.client_proc = None
        self.log_queue: queue.Queue[str] = queue.Queue()
        self.running = False
        self.onboarded = False
        self.queue = []
        self.routines = {}
        self.spend_today = 0.0
        self.spend_date = ""
        self.last_run = None
        self._run_lines = []
        self._say_lines = []
        self._tutor_steps = []
        self._speech_proc = None
        self._confirm_win = None
        self.language = "en"
        self.text_scale = 0
        self._onboarding = None
        self.sidebar_collapsed = False
        self._icon_cache = {}
        self._tooltip = None
        self._update_label = "Check for updates"
        self._update_state = "normal"
        self._build_ui()
        self._load_settings()
        _dl = deep_link_command(sys.argv[1:])
        if _dl:
            self._fill_command(_dl)
            self._log(f"Deep link received — command filled in (not run): {_dl}")
        self.after(350, self._show_onboarding)
        self.after(100, self._drain_log)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        if self.upstream is None:
            self._log("Could not find the bundled Freefall client/brain. "
                      "Set FREEFALL_UPSTREAM to the upstream AppImage contents.")
            self._set_status("Client not found", RED)
        else:
            self._log(f"Freefall {VERSION} ready.")
            self._log("Tip: start with the offline demo, then add your model key for real runs.")
            self._set_status("Ready", GREEN)

    @staticmethod
    def _sentence(text):
        """Field/section labels in sentence case (no eyebrow kickers)."""
        keep = {"API", "URL", "JSON", "STT", "OPENAI-COMPATIBLE"}
        if " · " in text:
            head, tail = text.split(" · ", 1)
            return f"{FreefallGUI._sentence(head)} ({FreefallGUI._sentence(tail).lower()})"
        words = []
        for i, word in enumerate(text.replace(" + ", " and ").split()):
            bare = word.strip("()")
            if bare in keep:
                words.append(word.replace(bare, "OpenAI-compatible" if bare == "OPENAI-COMPATIBLE" else bare))
            elif i == 0:
                words.append(word.capitalize())
            else:
                words.append(word.lower())
        return " ".join(words)

    def _label(self, parent, text, bg, fg=MUTED, font=(SEMIBOLD, 10)):
        if fg in (ACCENT_DARK, FAINT):  # labels are neutral; accent is for action/selection
            fg = MUTED
        return tk.Label(parent, text=self._sentence(text), bg=bg, fg=fg, font=font)

    def _entry(self, parent, var, bg=CARD, fg=INK, show=None):
        e = tk.Entry(parent, textvariable=var, font=(BODY, 11), relief="flat",
                     bg=bg, fg=fg, insertbackground=ACCENT_DARK,
                     highlightbackground=BORDER, highlightcolor=ACCENT_DARK,
                     highlightthickness=2)
        if show:
            e.configure(show=show)
        return e

    # shadcn SidebarMenu groups; icons are Lucide names (gui/icons/*.svg)
    NAV_GROUPS = [
        ("Platform", [("general", "General", "layout-dashboard"),
                      ("voice", "Voice", "mic"),
                      ("models", "Models", "cpu")]),
        ("Settings", [("safety", "Safety", "shield-check"),
                      ("shortcuts", "Shortcuts", "keyboard"),
                      ("privacy", "Privacy", "lock"),
                      ("about", "About", "info")]),
    ]
    NAV = [item for _g, items in NAV_GROUPS for item in items]

    def _build_ui(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TCombobox", font=(BODY, 11), fieldbackground="#fffaf5",
                        background=CARD, foreground=INK, bordercolor=BORDER,
                        arrowcolor=ACCENT, padding=6)
        style.map("TCombobox", fieldbackground=[("readonly", "#fffaf5")],
                  selectbackground=[("readonly", "#fffaf5")],
                  selectforeground=[("readonly", INK)])
        style.configure("Vertical.TScrollbar", troughcolor=LOG_BG,
                        background="#3a2a1e", arrowcolor=LOG_FG, bordercolor=LOG_BG)

        root = tk.Frame(self, bg=BG)
        root.pack(fill="both", expand=True)
        self._root_frame = root

        # ---------- sidebar (shadcn/ui Sidebar spec, dark variant) ----------
        self._sidebar = tk.Frame(root, bg=SB_BG, width=SB_WIDTH)
        self._sidebar.pack(side="left", fill="y")
        self._sidebar.pack_propagate(False)
        self._build_sidebar()

        # ---------- pages ----------
        self.pages = {}
        self.page_area = tk.Frame(root, bg=BG)
        self.page_area.pack(side="left", fill="both", expand=True)
        for key, *_ in self.NAV:
            page = tk.Frame(self.page_area, bg=BG)
            self.pages[key] = page
        self._build_general(self.pages["general"])
        self._build_voice(self.pages["voice"])
        self._build_models(self.pages["models"])
        self._build_safety(self.pages["safety"])
        self._build_shortcuts(self.pages["shortcuts"])
        self._build_privacy(self.pages["privacy"])
        self._build_about(self.pages["about"])
        self._show_page("general")
        self.bind_all("<Control-Return>", lambda _e: self._on_run())
        self.bind_all("<Control-d>", lambda _e: self._on_demo())
        self.bind_all("<Control-b>", lambda _e: self._toggle_sidebar())
        self.bind_all("<F8>", lambda _e: self._confirm_answer(True))
        self.bind_all("<F9>", lambda _e: self._confirm_answer(False))

    # ---------- shadcn sidebar ----------
    def _icon(self, name, variant="muted"):
        key = f"{name}:{variant}"
        if key not in self._icon_cache:
            data = ICONS_B64.get(key)
            self._icon_cache[key] = tk.PhotoImage(data=data) if data else None
        return self._icon_cache[key]

    def _menu_row(self, parent, key, label, icon_name, command, tooltip=None):
        """shadcn SidebarMenuButton: h-8, rounded-md, icon 16 + label 14, gap-2."""
        collapsed = self.sidebar_collapsed
        width = SB_RAIL - 16 if collapsed else SB_WIDTH - 16
        row = tk.Canvas(parent, width=width, height=32, bg=SB_BG,
                        highlightthickness=0, cursor="hand2", takefocus=1)
        row.pack(padx=8, pady=1)
        row.bind("<Button-1>", lambda _e: command())
        row.bind("<Return>", lambda _e: command())
        row.bind("<space>", lambda _e: command())
        row.bind("<Enter>", lambda _e: self._nav_hover(key, True, tooltip, row))
        row.bind("<Leave>", lambda _e: self._nav_hover(key, False))
        row.bind("<FocusIn>", lambda _e: (setattr(self, "_nav_focus", key),
                                          self._nav_hover(key, True)))
        row.bind("<FocusOut>", lambda _e: (setattr(self, "_nav_focus", None),
                                           self._nav_hover(key, False)))
        return row

    def _build_sidebar(self):
        side = self._sidebar
        for child in side.winfo_children():
            child.destroy()
        collapsed = self.sidebar_collapsed
        side.configure(width=SB_RAIL if collapsed else SB_WIDTH)
        self._hide_tooltip()

        # SidebarHeader: brand menu-button + PanelLeft trigger
        header = tk.Frame(side, bg=SB_BG)
        header.pack(fill="x", padx=8, pady=(12, 4))
        if not hasattr(self, "_logo_img"):
            self._logo_img = None
            logo_path = Path(__file__).resolve().parent / "logo-mark.png"
            if logo_path.exists():
                try:
                    self._logo_img = tk.PhotoImage(file=str(logo_path)).subsample(5, 5)
                except Exception:
                    self._logo_img = None
        if collapsed:
            if self._logo_img:
                tk.Label(header, image=self._logo_img, bg=SB_BG).pack(pady=(2, 6))
        else:
            brand = tk.Frame(header, bg=SB_BG)
            brand.pack(side="left", fill="x", expand=True)
            if self._logo_img:
                tk.Label(brand, image=self._logo_img, bg=SB_BG).pack(side="left")
            brand_text = tk.Frame(brand, bg=SB_BG)
            brand_text.pack(side="left", padx=(8, 0))
            tk.Label(brand_text, text="Freefall", bg=SB_BG, fg=SB_FG,
                     font=(SEMIBOLD, 11)).pack(anchor="w")
            tk.Label(brand_text, text="Talk, it clicks", bg=SB_BG, fg=SB_MUTED,
                     font=(BODY, 9)).pack(anchor="w")
        trigger = tk.Canvas(header if not collapsed else side, width=32, height=32,
                            bg=SB_BG, highlightthickness=0, cursor="hand2", takefocus=1)
        trigger.pack(side="right" if not collapsed else "top",
                     padx=0 if not collapsed else 12, pady=0 if not collapsed else 2)
        self._trigger = trigger
        self._draw_trigger()
        trigger.bind("<Button-1>", lambda _e: self._toggle_sidebar())
        trigger.bind("<Return>", lambda _e: self._toggle_sidebar())
        trigger.bind("<space>", lambda _e: self._toggle_sidebar())
        trigger.bind("<Enter>", lambda _e: self._nav_hover(
            "__trigger", True, "Toggle sidebar (Ctrl+B)", trigger))
        trigger.bind("<Leave>", lambda _e: self._nav_hover("__trigger", False))
        trigger.bind("<FocusIn>", lambda _e: (setattr(self, "_nav_focus", "__trigger"),
                                              self._nav_hover("__trigger", True)))
        trigger.bind("<FocusOut>", lambda _e: (setattr(self, "_nav_focus", None),
                                               self._nav_hover("__trigger", False)))

        tk.Frame(side, bg=SB_BORDER, height=1).pack(fill="x", padx=8, pady=(8, 4))

        # SidebarContent: groups + menu
        self.nav_btns = {}
        for group_label, items in self.NAV_GROUPS:
            if collapsed:
                tk.Frame(side, bg=SB_BORDER, height=1).pack(fill="x", padx=12, pady=6)
            else:
                tk.Label(side, text=group_label, bg=SB_BG, fg=SB_MUTED,
                         font=(SEMIBOLD, 9)).pack(anchor="w", padx=16, pady=(10, 4))
            for key, label, icon_name in items:
                row = self._menu_row(side, key, label, icon_name,
                                     lambda k=key: self._show_page(k), tooltip=label)
                self.nav_btns[key] = (row, label, icon_name)

        # SidebarFooter: separator, version, updates menu item
        footer = tk.Frame(side, bg=SB_BG)
        footer.pack(side="bottom", fill="x", pady=(4, 12))
        tk.Frame(footer, bg=SB_BORDER, height=1).pack(fill="x", padx=8, pady=(0, 8))
        self.update_status = tk.Label(
            footer, text=getattr(self, "_update_status_text", f"v{VERSION}"),
            bg=SB_BG, fg=SB_MUTED, font=(BODY, 9))
        if not collapsed:
            self.update_status.pack(anchor="w", padx=16, pady=(0, 4))
        self.update_btn = self._menu_row(footer, "__updates", "Check for updates",
                                         "refresh-cw", self._check_updates,
                                         tooltip="Check for updates")
        self._draw_nav()

    def _draw_trigger(self):
        c = self._trigger
        c.delete("all")
        hot = getattr(self, "_nav_hot", None) == "__trigger"
        if hot:
            rounded_rect(c, 1, 1, 31, 31, 6, fill=SB_ACCENT, outline="")
        img = self._icon("panel-left", "fg" if hot else "muted")
        if img:
            c.create_image(16, 16, image=img)
        if getattr(self, "_nav_focus", None) == "__trigger":
            rounded_rect(c, 1, 1, 31, 31, 6, fill="", outline=SB_PRIMARY, width=2)

    def _toggle_sidebar(self):
        self.sidebar_collapsed = not self.sidebar_collapsed
        self._build_sidebar()
        self._save_settings()

    def _nav_hover(self, key, on, tooltip=None, widget=None):
        self._nav_hot = key if on else None
        if on and widget is not None and tooltip and (
                self.sidebar_collapsed or key == "__trigger"):
            self.after(400, lambda: self._show_tooltip(tooltip, widget)
                       if getattr(self, "_nav_hot", None) == key else None)
        if not on:
            self._hide_tooltip()
        self._draw_nav()
        if hasattr(self, "_trigger"):
            self._draw_trigger()

    def _show_tooltip(self, text, widget):
        self._hide_tooltip()
        if not widget.winfo_exists():
            return
        tip = tk.Toplevel(self)
        tip.wm_overrideredirect(True)
        tip.configure(bg=SB_ACCENT)
        tk.Label(tip, text=text, bg=SB_ACCENT, fg=SB_ACCENT_FG,
                 font=(BODY, 10), padx=8, pady=4).pack()
        tip.wm_geometry(f"+{widget.winfo_rootx() + widget.winfo_width() + 8}"
                        f"+{widget.winfo_rooty() + 2}")
        self._tooltip = tip

    def _hide_tooltip(self):
        tip = getattr(self, "_tooltip", None)
        if tip is not None:
            try:
                tip.destroy()
            except Exception:
                pass
            self._tooltip = None

    def _draw_nav(self):
        collapsed = self.sidebar_collapsed
        width = SB_RAIL - 16 if collapsed else SB_WIDTH - 16
        rows = list(self.nav_btns.items())
        rows.append(("__updates", (self.update_btn, self._update_label, "refresh-cw")))
        for key, (row, label, icon_name) in rows:
            row.delete("all")
            selected = key == getattr(self, "current_page", None)
            hot = getattr(self, "_nav_hot", None) == key
            disabled = key == "__updates" and self._update_state != "normal"
            if selected or (hot and not disabled):
                rounded_rect(row, 0, 0, width, 32, 7, fill=SB_ACCENT, outline="")
            if selected:  # small brand indicator, shadcn active = accent bg
                rounded_rect(row, 0, 8, 3, 24, 1, fill=SB_PRIMARY, outline="")
            variant = "accent" if selected else ("fg" if hot and not disabled else "muted")
            img = self._icon(icon_name, variant)
            if img:
                row.create_image(width // 2 if collapsed else 16, 16, image=img)
            if not collapsed:
                text = STRINGS.get(getattr(self, "language", "en"), {}).get(key, label)
                fg = SB_MUTED if disabled else (SB_ACCENT_FG if selected or hot else "#e9dccb")
                row.create_text(32, 16, text=text, fill=fg, anchor="w",
                                font=(SEMIBOLD if selected else BODY, 11))
            if getattr(self, "_nav_focus", None) == key:
                rounded_rect(row, 1, 1, width - 1, 31, 6, fill="",
                             outline=SB_PRIMARY, width=2)

    def _set_update_btn(self, state=None, text=None):
        if state:
            self._update_state = state
        if text:
            self._update_label = text
        self._draw_nav()

    def _show_page(self, key):
        self.current_page = key
        for k, page in self.pages.items():
            if k == key:
                page.pack(fill="both", expand=True, padx=48, pady=36)
            else:
                page.pack_forget()
        self._draw_nav()

    def _page_head(self, page, title, sub):
        head = tk.Frame(page, bg=BG)
        head.pack(fill="x")
        text = tk.Frame(head, bg=BG)
        text.pack(side="left")
        tk.Label(text, text=title, bg=BG, fg=INK,
                 font=(SEMIBOLD, 21)).pack(anchor="w")
        tk.Label(text, text=sub, bg=BG, fg=MUTED, font=(BODY, 11)).pack(
            anchor="w", pady=(4, 0))
        return head

    def _card(self, page, title=None):
        card = tk.Frame(page, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="x", pady=(16, 0))
        if title:
            tk.Label(card, text=self._sentence(title), bg=CARD, fg=INK,
                     font=(SEMIBOLD, 12)).pack(anchor="w", padx=20, pady=(16, 8))
        return card

    PLACEHOLDER = "Type what you want Freefall to do…"

    def _build_general(self, page):
        # One job on this page: say the thing, run it. Everything else is
        # behind "More" or in the collapsed activity strip.
        head = tk.Frame(page, bg=BG)
        head.pack(fill="x", pady=(8, 0))
        tk.Label(head, text="What should Freefall do?", bg=BG, fg=INK,
                 font=(SEMIBOLD, 22)).pack(side="left")
        status = tk.Frame(head, bg=BG)
        status.pack(side="right", pady=6)
        self.status_dot = tk.Canvas(status, width=10, height=10, bg=BG,
                                    highlightthickness=0)
        self.status_dot.pack(side="left", padx=(0, 7))
        self._status_oval = self.status_dot.create_oval(1, 1, 9, 9, fill=GREEN, outline="")
        self.status_label = tk.Label(status, text="Ready", bg=BG, fg=MUTED,
                                     font=(BODY, 10))
        self.status_label.pack(side="left")

        # Hero command surface
        surface = tk.Frame(page, bg=CARD, highlightbackground=BORDER,
                           highlightthickness=1)
        surface.pack(fill="x", pady=(28, 0))
        self.command = tk.Text(surface, height=3, font=(BODY, 15), relief="flat",
                               bg=CARD, fg=FAINT, wrap="word", padx=20, pady=16,
                               highlightthickness=0, insertbackground=ACCENT_DARK,
                               spacing1=3, spacing3=4)
        self.command.pack(fill="x")
        self.command.insert("1.0", self.PLACEHOLDER)
        self._placeholder_on = True
        self.command.bind("<KeyPress>", self._command_key)
        self.command.bind("<FocusOut>", self._command_blur)
        self.command.configure(selectbackground=ACCENT_SOFT, selectforeground=INK)
        hair = tk.Frame(surface, bg=BORDER, height=1)
        hair.pack(fill="x", padx=20)
        bar = tk.Frame(surface, bg=CARD)
        bar.pack(fill="x", padx=14, pady=10)
        self.mode_var = tk.StringVar(value="dry-run")
        self.segmented = SegmentedControl(
            bar, [(v, l) for v, l, _ in MODES], self._select_mode, bg=CARD)
        self.segmented.pack(side="left")
        self.run_btn = PillButton(bar, "Run", self._on_run, width=104, height=44,
                                  font=(SEMIBOLD, 12), bg=CARD)
        self.run_btn.pack(side="right")
        self.stop_btn = PillButton(bar, "Stop", self._on_stop, width=64, height=44,
                                   style="text", fg=RED, font=(SEMIBOLD, 11), bg=CARD)
        self.stop_btn.pack(side="right", padx=(0, 4))
        self.stop_btn.configure(state="disabled")
        self.demo_btn = PillButton(bar, "Offline demo", self._on_demo, width=118,
                                   height=44, style="text", fg=MUTED,
                                   font=(BODY, 11), bg=CARD)
        self.demo_btn.pack(side="right")
        self.mode_hint = tk.Label(page, text="", bg=BG, fg=MUTED,
                                  wraplength=680, justify="left", font=(BODY, 9))
        self.mode_hint.pack(anchor="w", pady=(10, 0))

        chips = tk.Frame(page, bg=BG)
        chips.pack(fill="x", pady=(18, 0))
        for text in SUGGESTIONS[:3]:
            PillButton(chips, text, lambda t=text: self._fill_command(t),
                       width=max(170, 7 * len(text) + 30), height=34, style="soft",
                       font=(BODY, 9)).pack(side="left", padx=(0, 8))

        consent_row = tk.Frame(page, bg=BG)
        consent_row.pack(fill="x", pady=(22, 0))
        self.consent_var = tk.BooleanVar(value=False)
        self.consent_box = tk.Canvas(consent_row, width=28, height=28, bg=BG,
                                     highlightthickness=0, cursor="hand2", takefocus=1)
        self.consent_box.pack(side="left", anchor="n")
        self.consent_box.bind("<Button-1>", lambda _e: self._toggle_consent())
        self.consent_box.bind("<space>", lambda _e: self._toggle_consent())
        self.consent_box.bind("<Return>", lambda _e: self._toggle_consent())
        self._draw_consent()
        tk.Label(consent_row,
                 text="Real runs send my screen and request to the provider in "
                      "Models. The offline demo sends nothing.",
                 bg=BG, fg=MUTED, wraplength=620, justify="left",
                 font=(BODY, 10)).pack(side="left", padx=(6, 0), pady=3)

        self.banner = tk.Label(page, text="", bg="#fff1e8", fg=ACCENT_DARK,
                               font=(SEMIBOLD, 10), anchor="w", padx=12, pady=0)
        self.history_frame = tk.Frame(page, bg=BG)
        self.history_frame.pack(fill="x", pady=(14, 0))
        self.history = getattr(self, "history", [])
        self._refresh_history()

        # Progressive disclosure: every secondary tool lives here, collapsed.
        self._more_open = False
        self.more_btn = PillButton(page, "More tools  +", self._toggle_more,
                                   width=118, height=36, style="text", fg=MUTED,
                                   font=(SEMIBOLD, 10))
        self.more_btn.pack(anchor="w", pady=(16, 0))
        self.more_frame = tk.Frame(page, bg=BG)
        ctx = tk.Frame(self.more_frame, bg=BG)
        ctx.pack(fill="x", pady=(6, 0))
        self._label(ctx, "Selected-text context (optional)", BG, FAINT).pack(side="left")
        self.context_var = tk.StringVar()
        self._entry(ctx, self.context_var, bg=CARD).pack(
            side="left", fill="x", expand=True, padx=(10, 0), ipady=5)
        _tools = [("Add to queue", self._queue_add, 112), ("Undo that", self._undo, 92),
                  ("Export receipt", self._export_receipt, 124),
                  ("Copy as JSON", self._copy_result, 112),
                  ("Ask about a region", self._ask_region, 146),
                  ("Export diagnostics", self._export_diagnostics, 148),
                  ("Next tutor step", self._tutor_next, 132),
                  ("Check system", self._run_doctor, 112)]
        for _row_items in (_tools[:4], _tools[4:]):
            tools = tk.Frame(self.more_frame, bg=BG)
            tools.pack(fill="x", pady=(10, 0))
            for _t, _c, _w in _row_items:
                PillButton(tools, _t, _c, width=_w, height=36, style="soft",
                           font=(BODY, 9)).pack(side="left", padx=(0, 8))
            if _row_items is _tools[:4]:
                self.queue_label = tk.Label(tools, text="", bg=BG, fg=MUTED,
                                            font=(BODY, 9))
                self.queue_label.pack(side="left", padx=6)
        rrow = tk.Frame(self.more_frame, bg=BG)
        rrow.pack(fill="x", pady=(16, 4))
        self._label(rrow, "Routine", BG, FAINT).pack(side="left")
        self.routine_name_var = tk.StringVar()
        _rn = self._entry(rrow, self.routine_name_var, bg=CARD)
        _rn.configure(width=12)
        _rn.pack(side="left", padx=(8, 6), ipady=4)
        self.routine_pick_var = tk.StringVar()
        self.routine_pick = ttk.Combobox(rrow, textvariable=self.routine_pick_var,
                                         state="readonly", values=[], width=13,
                                         font=(BODY, 10))
        self.routine_pick.pack(side="left", padx=(0, 6))
        PillButton(rrow, "Save routine", self._routine_save, width=104, height=36,
                   style="text", fg=MUTED, font=(BODY, 9)).pack(side="left", padx=(0, 4))
        PillButton(rrow, "Run routine", self._routine_run, width=102, height=36,
                   style="soft", font=(BODY, 9)).pack(side="left", padx=(0, 6))
        self.schedule_var = tk.StringVar(value="30")
        _se = self._entry(rrow, self.schedule_var, bg=CARD)
        _se.configure(width=5)
        _se.pack(side="left", ipady=4)
        tk.Label(rrow, text="min", bg=BG, fg=MUTED, font=(BODY, 9)).pack(
            side="left", padx=(4, 6))
        PillButton(rrow, "Schedule", self._routine_schedule, width=88, height=36,
                   style="text", fg=MUTED, font=(BODY, 9)).pack(side="left")

        # Activity: slim strip, expands on demand (and when a run starts).
        strip = tk.Frame(page, bg=BG)
        strip.pack(fill="x", pady=(26, 0))
        self._label(strip, "Activity", BG, FAINT).pack(side="left")
        self.log_preview = tk.Label(strip, text="Nothing yet — run a command or the demo.",
                                    bg=BG, fg=FAINT, font=(BODY, 9))
        self.log_preview.pack(side="left", padx=(10, 0))
        self._log_open = False
        self.log_btn = PillButton(strip, "Show", self._toggle_log, width=64,
                                  height=32, style="text", fg=MUTED, font=(BODY, 9))
        self.log_btn.pack(side="right")
        self.log_frame = tk.Frame(page, bg=LOG_BG, height=128)
        self.log_frame.pack_propagate(False)
        self.log = tk.Text(self.log_frame, bg=LOG_BG, fg=LOG_FG, font=(MONO, 9),
                           relief="flat", wrap="word", padx=16, pady=12,
                           state="disabled", spacing1=2, spacing3=2)
        scroll = ttk.Scrollbar(self.log_frame, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set,
                           selectbackground=ACCENT_DARK, selectforeground="white")
        self.log.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.after(200, lambda: self.command.focus_set())

    def _command_key(self, e=None):
        if getattr(self, "_placeholder_on", False) and e is not None and e.char and e.char.isprintable():
            self.command.delete("1.0", "end")
            self.command.configure(fg=INK)
            self._placeholder_on = False

    def _command_blur(self, _e=None):
        if not self.command.get("1.0", "end").strip():
            self.command.delete("1.0", "end")
            self.command.insert("1.0", self.PLACEHOLDER)
            self.command.configure(fg=FAINT)
            self._placeholder_on = True

    def command_text(self):
        if getattr(self, "_placeholder_on", False):
            return ""
        return self.command.get("1.0", "end").strip()

    def _toggle_more(self):
        self._more_open = not self._more_open
        if self._more_open:
            self.more_frame.pack(fill="x", after=self.more_btn)
            self.more_btn.configure(text="More tools  −")
        else:
            self.more_frame.pack_forget()
            self.more_btn.configure(text="More tools  +")

    def _toggle_log(self):
        self._log_open = not self._log_open
        if self._log_open:
            self.log_frame.pack(fill="x", pady=(10, 0))
            self.log_btn.configure(text="Hide")
        else:
            self.log_frame.pack_forget()
            self.log_btn.configure(text="Show")

    def _expand_log(self):
        if not getattr(self, "_log_open", False):
            self._toggle_log()

    def _build_voice(self, page):
        self._page_head(page, "Voice", "Talk to Freefall — coming to the Linux GUI.")
        card = self._card(page, "VOICE INPUT")
        tk.Label(card, text="The macOS app listens for your voice. This Linux GUI is text-first "
                            "for now: type your command in General and press Run (Ctrl+Enter).\n\n"
                            "The full upstream voice-and-screen client and brain are bundled "
                            "inside this AppImage, unmodified — voice controls land here as the "
                            "Linux client grows them.",
                 bg=CARD, fg=INK, justify="left", wraplength=660,
                 font=(BODY, 11)).pack(anchor="w", padx=18, pady=(4, 16))
        card = self._card(page, "LIVE VOICE + SPEECH")
        grid = tk.Frame(card, bg=CARD)
        grid.pack(fill="x", padx=18, pady=(2, 6))
        self._label(grid, "LIVE PROVIDER", CARD, FAINT).grid(row=0, column=0, sticky="w")
        self.live_provider_var = tk.StringVar(value="gemini-live")
        ttk.Combobox(grid, textvariable=self.live_provider_var, state="readonly",
                     values=["gemini-live", "openai-realtime", "qwen-live", "off"],
                     font=(BODY, 10), width=20).grid(row=0, column=1, padx=10, sticky="w")
        self._label(grid, "SPEECH RECOGNITION", CARD, FAINT).grid(row=1, column=0, sticky="w", pady=6)
        self.stt_var = tk.StringVar(value="on-device")
        stt = ttk.Combobox(grid, textvariable=self.stt_var, state="readonly",
                           values=["on-device", "cloud"], font=(BODY, 10), width=20)
        stt.grid(row=1, column=1, padx=10, sticky="w")
        stt.bind("<<ComboboxSelected>>", lambda _e: self._voice_warning())
        self.speak_var = tk.BooleanVar(value=False)
        tk.Checkbutton(card, text="Speak replies aloud (first sentence immediately; "
                                  "Stop / new run cuts speech off)",
                       variable=self.speak_var, bg=CARD, fg=INK, font=(BODY, 10),
                       activebackground=CARD, selectcolor=ACCENT_SOFT,
                       relief="flat", bd=0, highlightthickness=0).pack(
                           anchor="w", padx=18, pady=(4, 2))
        self.voice_warn = tk.Label(card, text="", bg=CARD, fg=RED, justify="left",
                                   wraplength=660, font=(SEMIBOLD, 10))
        self.voice_warn.pack(anchor="w", padx=18, pady=(2, 14))
        self._voice_warning()

    def _build_models(self, page):
        self._page_head(page, "Models", "Brain, provider and your API key.")
        brain = self._card(page, "Brain status")
        row = tk.Frame(brain, bg=CARD)
        row.pack(fill="x", padx=18, pady=(2, 4))
        self.brain_dot = tk.Canvas(row, width=14, height=14, bg=CARD, highlightthickness=0)
        self.brain_dot.pack(side="left", padx=(18, 4))
        self.brain_dot.create_oval(2, 2, 12, 12, fill=FAINT, outline="")
        self.brain_status = tk.Label(row, text="Not checked yet", bg=CARD, fg=MUTED,
                                     font=(BODY, 10))
        self.brain_status.pack(side="left")
        tk.Label(row, text=f"ws://127.0.0.1:{BRAIN_PORT}/v1/session", bg="#fffaf5",
                 fg=MUTED, font=(MONO, 9), padx=10, pady=5).pack(side="left", padx=14)
        PillButton(row, "Check now", self._check_brain, width=104, height=40,
                   style="ghost", fg=INK, font=(SEMIBOLD, 10), bg=CARD).pack(side="right")
        tk.Label(brain, text="Freefall starts its own brain when you press Run, with your "
                             "model and key. Nothing runs in the background before that.",
                 bg=CARD, fg=MUTED, justify="left", wraplength=660,
                 font=(BODY, 10)).pack(anchor="w", padx=18, pady=(4, 16))

        model = self._card(page)
        model.columnconfigure(0, weight=1)
        model.columnconfigure(1, weight=1)
        self._label(model, "PROVIDER AND MODEL", CARD, ACCENT_DARK).grid(
            row=0, column=0, sticky="w", padx=18, pady=(14, 6))
        self._label(model, "API KEY · NEVER SAVED", CARD, ACCENT_DARK).grid(
            row=0, column=1, sticky="w", padx=8, pady=(14, 6))
        self.preset_var = tk.StringVar(value=PROVIDER_PRESETS[0][0])
        preset = ttk.Combobox(model, textvariable=self.preset_var, state="readonly",
                              values=[p[0] for p in PROVIDER_PRESETS], font=(BODY, 11))
        preset.grid(row=1, column=0, sticky="ew", padx=(18, 8))
        preset.bind("<<ComboboxSelected>>", self._on_preset_change)
        self.key_var = tk.StringVar()
        self._entry(model, self.key_var, bg="#fffaf5", show="•").grid(
            row=1, column=1, sticky="ew", padx=(8, 18), ipady=6)
        self.provider_var = tk.StringVar(value="fake:demo")
        self._entry(model, self.provider_var, bg="#fffaf5").grid(
            row=2, column=0, sticky="ew", padx=(18, 8), pady=(8, 14), ipady=6)
        self.key_hint = tk.Label(model, text="Not needed for the offline demo.",
                                 bg=CARD, fg=MUTED, font=(BODY, 9))
        self.key_hint.grid(row=2, column=1, sticky="w", padx=8, pady=(8, 14))
        self._label(model, "CUSTOM BASE URL · OPENAI-COMPATIBLE ONLY", CARD, ACCENT_DARK).grid(
            row=3, column=0, sticky="w", padx=18, pady=(2, 6))
        self.base_url_var = tk.StringVar()
        self._entry(model, self.base_url_var, bg="#fffaf5").grid(
            row=4, column=0, sticky="ew", padx=(18, 8), pady=(0, 6), ipady=6)
        tk.Label(model, text="e.g. http://localhost:1234/v1 (LM Studio). Saved; the key is not.",
                 bg=CARD, fg=MUTED, font=(BODY, 9)).grid(
                     row=4, column=1, sticky="w", padx=8, pady=(0, 6))
        card = self._card(page, "FALLBACK + SPEND")
        grid = tk.Frame(card, bg=CARD)
        grid.pack(fill="x", padx=18, pady=(2, 6))
        grid.columnconfigure(1, weight=1)
        self._label(grid, "FALLBACK PROVIDER", CARD, FAINT).grid(row=0, column=0, sticky="w")
        self.fallback_var = tk.StringVar()
        self._entry(grid, self.fallback_var, bg="#fffaf5").grid(
            row=0, column=1, sticky="ew", padx=(10, 0), ipady=5)
        tk.Label(grid, text="For example: gemini:gemini-3.1-flash-lite. Retried once if "
                            "the main provider fails or rate-limits (429).",
                 bg=CARD, fg=MUTED, font=(BODY, 9), wraplength=480,
                 justify="left").grid(row=1, column=1, sticky="w", padx=(10, 0))
        self._label(grid, "DAILY BUDGET $", CARD, FAINT).grid(row=2, column=0, sticky="w", pady=(8, 0))
        self.budget_var = tk.StringVar(value="0")
        self._entry(grid, self.budget_var, bg="#fffaf5").grid(
            row=2, column=1, sticky="w", padx=(10, 0), pady=(8, 0), ipady=5)
        self.spend_label = tk.Label(card, text="Spend today: $0.00 (0 = no cap)",
                                    bg=CARD, fg=INK, font=(SEMIBOLD, 10))
        self.spend_label.pack(anchor="w", padx=18, pady=(6, 14))

    def _build_safety(self, page):
        self._page_head(page, "Safety", "How much Freefall may do on its own.")
        self._label(page, "Mode", BG, FAINT).pack(anchor="w", pady=(18, 8))
        self.mode_btns = {}
        short_hints = {"dry-run": "Plans only — clicks nothing",
                       "guide": "Explains and points",
                       "background": "Acts in one named app"}
        cards = tk.Frame(page, bg=BG)
        cards.pack(fill="x")
        for value, label, _hint in MODES:
            card = ModeCard(cards, value, label, short_hints[value], self._select_mode,
                            width=232, height=60, bg=BG)
            card.pack(side="left", padx=(0, 12))
            self.mode_btns[value] = card
        self.safety_mode_hint = tk.Label(page, text="", bg=BG, fg=MUTED,
                                  wraplength=660, justify="left", font=(BODY, 10))
        self.safety_mode_hint.pack(anchor="w", pady=(10, 0))

        card = self._card(page, "PRIVATE APP · BACKGROUND MODE")
        self.private_var = tk.StringVar()
        self._entry(card, self.private_var, bg="#fffaf5").pack(
            fill="x", padx=18, pady=(2, 8), ipady=7)
        tk.Label(card, text="For example: Firefox or Files. Background mode acts only "
                            "inside this app; your pointer stays put.",
                 bg=CARD, fg=MUTED, font=(BODY, 10)).pack(anchor="w", padx=18, pady=(0, 10))

        card = self._card(page, "ALWAYS TRUE")
        tk.Label(card, text="•  Dry-run is the default and never clicks.\n"
                            "•  Esc twice stops everything, immediately.\n"
                            "•  Nothing is sent before you tick consent in General.\n"
                            "•  Your API key is never saved to disk.",
                 bg=CARD, fg=INK, justify="left", font=(BODY, 10)).pack(
                     anchor="w", padx=18, pady=(2, 10))
        card = self._card(page, "EXTRA GUARDS")
        self.confirm_unavailable_var = tk.BooleanVar(value=False)
        self.terminal_fg_var = tk.BooleanVar(value=True)
        self.tutor_var = tk.BooleanVar(value=False)
        for _var, _txt in [
                (self.confirm_unavailable_var,
                 "Ask me to confirm when the risk decider is unavailable"),
                (self.terminal_fg_var,
                 "Terminals foreground-only: refuse background mode for terminal apps"),
                (self.tutor_var,
                 "Tutor walkthrough: show guide steps one at a time (Next tutor step button)")]:
            tk.Checkbutton(card, text=_txt, variable=_var, bg=CARD, fg=INK,
                           font=(BODY, 10), activebackground=CARD,
                           selectcolor=ACCENT_SOFT, relief="flat", bd=0,
                           highlightthickness=0).pack(anchor="w", padx=18, pady=2)
        self._label(card, "NEVER-TOUCH APPS (COMMA-SEPARATED)", CARD, FAINT).pack(
            anchor="w", padx=18, pady=(10, 4))
        self.never_touch_var = tk.StringVar(value=NEVER_TOUCH_DEFAULT)
        self._entry(card, self.never_touch_var, bg="#fffaf5").pack(
            fill="x", padx=18, pady=(0, 4), ipady=6)
        tk.Label(card, text="Defaults to common password managers (Keeper, Enpass, NordPass, "
                            "Password Safe). Freefall refuses to "
                            "run in these apps. Full frame blackout "
                            "still needs client support upstream.",
                 bg=CARD, fg=MUTED, font=(BODY, 9), wraplength=640, justify="left").pack(anchor="w", padx=18, pady=(0, 14))
        self._on_mode_change()

    def _build_shortcuts(self, page):
        self._page_head(page, "Shortcuts", "Keys that work anywhere in this window.")
        card = self._card(page, "KEYBOARD")
        rows = [("Ctrl + Enter", "Run the command"),
                ("Ctrl + D", "Run the offline demo"),
                ("Esc  Esc", "Stop everything (upstream kill switch)"),
                ("Ctrl + B", "Collapse / expand the sidebar"),
                ("F8 / F9", "Approve / deny a confirmation dialog"),
                ("Tab + Enter", "Move between controls and activate (accessibility)")]
        for keys, what in rows:
            row = tk.Frame(card, bg=CARD)
            row.pack(fill="x", padx=18, pady=8)
            tk.Label(row, text=keys, bg="#fffaf5", fg=INK, font=(MONO, 10, "bold"),
                     padx=12, pady=6, width=16).pack(side="left")
            tk.Label(row, text=what, bg=CARD, fg=MUTED, font=(BODY, 11)).pack(
                side="left", padx=14)
        tk.Frame(card, bg=CARD, height=8).pack()

    def _build_privacy(self, page):
        self._page_head(page, "Privacy", "What leaves this computer, and when.")
        card = self._card(page, "THE SHORT VERSION")
        tk.Label(card, text="•  Offline demo: nothing leaves this computer. Fake screen, local decider.\n"
                            "•  Real run: your screen and request go to the model provider you "
                            "chose in Models — only after you tick consent.\n"
                            "•  Your API key is passed to the brain in memory only. It is never "
                            "written to disk.\n"
                            "•  Settings (mode, model choice) are saved locally in "
                            "~/.config/freefall-gui/. No account, no telemetry in this GUI.",
                 bg=CARD, fg=INK, justify="left", wraplength=660,
                 font=(BODY, 11)).pack(anchor="w", padx=18, pady=(4, 16))

    def _build_about(self, page):
        self._page_head(page, "About", "Freefall for Linux — unofficial GUI edition.")
        card = self._card(page, "VERSION")
        tk.Label(card, text=f"Freefall GUI {VERSION}  ·  upstream Freefall 0.3.0 (MIT)\n"
                            "Inner core: brain at upstream main 75d63e7e (2026-12-24), client v0.3.1.\n"
                            "Created by Graytellbot, part of Graytell AI Safety Research Lab.\n"
                            "Original Freefall: github.com/walidboulanouar/freefall — "
                            "client and brain bundled unmodified.\n"
                            "Icons: Lucide (ISC License, lucide.dev).",
                 bg=CARD, fg=INK, justify="left", font=(BODY, 11)).pack(
                     anchor="w", padx=18, pady=(4, 8))
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x", padx=18, pady=(6, 16))
        PillButton(row, "Check for updates", self._check_updates, width=200, height=44,
                   font=(SEMIBOLD, 10), bg=CARD).pack(side="left")
        PillButton(row, "Website", lambda: self._open_url(
            "https://graytellbot.github.io/FreeFall-for-Linux/"),
            width=120, height=44, style="soft", font=(SEMIBOLD, 10), bg=CARD).pack(
                side="left", padx=10)
        PillButton(row, "GitHub", lambda: self._open_url(
            "https://github.com/Graytellbot/FreeFall-for-Linux"),
            width=120, height=44, style="ghost", fg=INK, font=(SEMIBOLD, 10),
            bg=CARD).pack(side="left")
        card = self._card(page, "LANGUAGE + ACCESSIBILITY + SUPPORT")
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x", padx=18, pady=(4, 6))
        self._label(row, "LANGUAGE", CARD, FAINT).pack(side="left")
        self.language_var = tk.StringVar(value="en")
        lang = ttk.Combobox(row, textvariable=self.language_var, state="readonly",
                            values=list(STRINGS), font=(BODY, 10), width=10)
        lang.pack(side="left", padx=10)
        lang.bind("<<ComboboxSelected>>", lambda _e: self._set_language())
        PillButton(row, "Text −", lambda: self._text_scale(-1), width=76, height=40,
                   style="ghost", fg=INK, font=(SEMIBOLD, 9), bg=CARD).pack(side="left", padx=(8, 6))
        PillButton(row, "Text +", lambda: self._text_scale(1), width=76, height=40,
                   style="ghost", fg=INK, font=(SEMIBOLD, 9), bg=CARD).pack(side="left")
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x", padx=18, pady=(2, 14))
        PillButton(row, "Diagnostics bundle", self._export_diagnostics, width=180,
                   height=40, style="soft", font=(SEMIBOLD, 9), bg=CARD).pack(side="left")
        PillButton(row, "Install freefall:// handler", self._install_desktop_handler,
                   width=220, height=40, style="ghost", fg=INK,
                   font=(SEMIBOLD, 9), bg=CARD).pack(side="left", padx=10)
        card = self._card(page, "GETTING STARTED")
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x", padx=18, pady=(4, 16))
        tk.Label(row, text="New here? Replay the welcome tour.", bg=CARD, fg=MUTED,
                 font=(BODY, 11)).pack(side="left")
        PillButton(row, "Replay onboarding", lambda: self._show_onboarding(force=True),
                   width=190, height=44, style="soft", font=(SEMIBOLD, 10),
                   bg=CARD).pack(side="right")

    # ---------- onboarding ----------
    def _show_onboarding(self, force=False):
        if getattr(self, "_onboarding", None) is not None:
            return
        if not force and getattr(self, "onboarded", False):
            return
        self._ob_step = 0
        overlay = tk.Frame(self, bg=SIDEBAR)
        overlay.place(relx=0, rely=0, relwidth=1, relheight=1)
        self._onboarding = overlay
        card = tk.Frame(overlay, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        card.place(relx=0.5, rely=0.5, anchor="center", width=640, height=520)
        self._ob_card = card
        self._ob_body = tk.Frame(card, bg=CARD)
        self._ob_body.pack(fill="both", expand=True, padx=36, pady=(30, 0))
        foot = tk.Frame(card, bg=CARD)
        foot.pack(fill="x", padx=36, pady=24)
        self._ob_skip = PillButton(foot, "Skip", self._finish_onboarding, width=90,
                                   height=44, style="ghost", fg=MUTED,
                                   font=(SEMIBOLD, 10), bg=CARD)
        self._ob_skip.pack(side="left")
        self._ob_next = PillButton(foot, "Next →", self._ob_advance, width=150, height=44,
                                   font=(SEMIBOLD, 11), bg=CARD)
        self._ob_next.pack(side="right")
        self._ob_dots = tk.Canvas(foot, width=90, height=44, bg=CARD, highlightthickness=0)
        self._ob_dots.pack(side="right", padx=16)
        self._render_ob_step()

    def _ob_steps(self):
        return [
            ("Welcome to Freefall", "TALK, IT CLICKS",
             "Freefall is an AI agent that sees your screen and acts in your apps — "
             "now with a proper GUI on Linux.\n\nType what you want, press Run, "
             "and watch it plan or act. Esc twice stops everything, always."),
            ("Pick how brave it is", "SAFETY FIRST",
             "Dry-run (the default) plans on your real screen and clicks nothing.\n\n"
             "Guide explains and points. Background acts inside one app you name, "
             "while your pointer stays put.\n\nChange it anytime in Safety."),
            ("Bring your own brain", "ANY MODEL",
             "Use OpenAI, Anthropic, Gemini, OpenRouter or a local Ollama model — "
             "pick in Models and paste your key. It is never saved.\n\n"
             "No key yet? The offline demo runs with a fake screen and sends nothing."),
            ("Nothing sent silently", "CONSENT",
             "On a real run, your screen and request go to the provider you chose — "
             "only after you tick the consent box in General.\n\n"
             "That's it. You're ready."),
        ]

    def _render_ob_step(self):
        for child in self._ob_body.winfo_children():
            child.destroy()
        steps = self._ob_steps()
        title, kicker, body = steps[self._ob_step]
        if self._logo_img is not None:
            tk.Label(self._ob_body, image=self._logo_img, bg=CARD).pack(anchor="w")
        tk.Label(self._ob_body, text=title, bg=CARD, fg=INK,
                 font=(DISPLAY, 26, "bold")).pack(anchor="w", pady=(16, 0))
        tk.Label(self._ob_body, text=body, bg=CARD, fg=MUTED, justify="left",
                 wraplength=560, font=(BODY, 12)).pack(anchor="w", pady=(12, 0))
        self._ob_dots.delete("all")
        for i in range(len(steps)):
            x = 8 + i * 20
            fill = ACCENT if i == self._ob_step else "#eadfce"
            self._ob_dots.create_oval(x, 18, x + 9, 27, fill=fill, outline="")
        last = self._ob_step == len(steps) - 1
        self._ob_next.configure(text="Start using Freefall" if last else "Next →")

    def _ob_advance(self):
        if self._ob_step >= len(self._ob_steps()) - 1:
            self._finish_onboarding()
        else:
            self._ob_step += 1
            self._render_ob_step()

    def _finish_onboarding(self):
        self.onboarded = True
        self._save_settings()
        if getattr(self, "_onboarding", None) is not None:
            self._onboarding.destroy()
            self._onboarding = None
        self.sidebar_collapsed = False
        self._icon_cache = {}
        self._tooltip = None
        self._update_label = "Check for updates"
        self._update_state = "normal"

    # ---------- updates ----------
    def _open_url(self, url):
        import webbrowser
        webbrowser.open(url)

    def _check_brain(self):
        def probe():
            sock = socket.socket()
            sock.settimeout(0.6)
            ok = sock.connect_ex(("127.0.0.1", BRAIN_PORT)) == 0
            sock.close()
            self.after(0, lambda: self._brain_result(ok))
        threading.Thread(target=probe, daemon=True).start()

    def _brain_result(self, ok):
        self.brain_dot.delete("all")
        self.brain_dot.create_oval(2, 2, 12, 12, fill=GREEN if ok else RED, outline="")
        self.brain_status.configure(
            text="Reachable" if ok else "Not reachable — starts when you press Run")

    def _set_update_status(self, text):
        self._update_status_text = text
        if hasattr(self, "update_status") and self.update_status.winfo_exists():
            self.update_status.configure(text=text)
        self._log(f"[update] {text}")

    def _check_updates(self):
        if getattr(self, "_updating", False):
            return
        self._updating = True
        self._set_update_btn(state="disabled", text="Checking…")
        threading.Thread(target=self._update_worker, daemon=True).start()

    def _update_worker(self):
        import hashlib
        import urllib.request
        api = "https://api.github.com/repos/Graytellbot/FreeFall-for-Linux/releases/latest"
        try:
            self.after(0, lambda: self._set_update_status("Checking GitHub…"))
            req = urllib.request.Request(api, headers={"User-Agent": "Freefall-GUI",
                                                        "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                release = json.loads(resp.read().decode())
            tag = release.get("tag_name", "")
            latest = tag.lstrip("v")
            def ver_key(v):
                import re
                return tuple(int(n) for n in re.findall(r"\d+", v))
            if ver_key(latest) <= ver_key(VERSION):
                self.after(0, lambda: self._set_update_status(f"v{VERSION} · latest ✓"))
                return
            asset = next((a for a in release.get("assets", [])
                          if a.get("name") == "Freefall-GUI-x86_64.AppImage"), None)
            if asset is None:
                self.after(0, lambda: self._set_update_status("No AppImage in latest release"))
                return
            dest_dir = Path.home() / "Downloads"
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_dir / "Freefall-GUI-x86_64.AppImage"
            if dest.exists():
                dest = dest_dir / f"Freefall-GUI-{latest}.AppImage"
            self.after(0, lambda: self._set_update_status(f"Downloading {tag}…"))
            digest = hashlib.sha256()
            total = asset.get("size") or 0
            done = 0
            req = urllib.request.Request(asset["browser_download_url"],
                                         headers={"User-Agent": "Freefall-GUI"})
            with urllib.request.urlopen(req, timeout=60) as resp, open(dest, "wb") as out:
                while True:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    if total:
                        pct = int(done * 100 / total)
                        self.after(0, lambda p=pct: self._set_update_status(
                            f"Downloading {tag} · {p}%"))
            expected = (asset.get("digest") or "").removeprefix("sha256:")
            if expected and digest.hexdigest() != expected:
                dest.unlink(missing_ok=True)
                self.after(0, lambda: self._set_update_status("Checksum mismatch — deleted"))
                return
            dest.chmod(0o755)
            self.after(0, lambda: self._update_done(tag, dest))
        except Exception as exc:
            self.after(0, lambda: self._set_update_status(f"Update failed: {exc}"))
        finally:
            self._updating = False
            self.after(0, lambda: self._set_update_btn(
                state="normal", text="Check for updates"))

    def _update_done(self, tag, dest):
        self._set_update_status(f"{tag} downloaded ✓")
        self._log(f"[update] Saved to {dest} (SHA-256 verified). "
                  "Close this window and run the new AppImage.")
        messagebox.showinfo("Update downloaded",
                            f"Freefall {tag} is ready:\n{dest}\n\n"
                            "Close this window and run the new AppImage.")


    def _fill_command(self, text):
        self._placeholder_on = False
        self.command.configure(fg=INK)
        self.command.delete("1.0", "end")
        self.command.insert("1.0", text)
        self.command.focus_set()

    def _toggle_consent(self):
        self.consent_var.set(not self.consent_var.get())
        self._draw_consent()

    def _draw_consent(self):
        c = self.consent_box
        c.delete("all")
        if self.consent_var.get():
            rounded_rect(c, 4, 4, 24, 24, 6, fill=ACCENT_DARK, outline="")
            c.create_text(14, 15, text="✓", fill="white", font=(BODY, 11, "bold"))
        else:
            rounded_rect(c, 4, 4, 24, 24, 6, fill=CARD, outline=FAINT, width=2)

    def _select_mode(self, value):
        self.mode_var.set(value)
        self._on_mode_change()

    def _set_status(self, text, color):
        if hasattr(self, "status_label"):
            self.status_label.configure(text=text)
            self.status_dot.itemconfigure(self._status_oval, fill=color)

    def _log(self, line):
        self.log_queue.put(str(line).rstrip("\n"))

    def _drain_log(self):
        try:
            while True:
                line = self.log_queue.get_nowait()
                self.log.configure(state="normal")
                self.log.insert("end", line + "\n")
                if hasattr(self, "log_preview") and line.strip():
                    self.log_preview.configure(text=line.strip()[:72])
                self.log.see("end")
                self.log.configure(state="disabled")
        except queue.Empty:
            pass
        self.after(100, self._drain_log)

    def _refresh_history(self):
        frame = getattr(self, "history_frame", None)
        if frame is None:
            return
        for child in frame.winfo_children():
            child.destroy()
        hist = getattr(self, "history", [])
        if not hist:
            return
        tk.Label(frame, text="Recent", bg=BG, fg=MUTED, font=(SEMIBOLD, 9)).pack(side="left", padx=(0, 8))
        for item in hist[:3]:
            label = item if len(item) <= 34 else item[:33] + "…"
            chip = tk.Label(frame, text=label, bg="#f7efe6", fg=MUTED,
                            font=(BODY, 9), padx=10, pady=4, cursor="hand2")
            chip.pack(side="left", padx=(0, 8))
            chip.bind("<Button-1>", lambda _e, t=item: self._fill_command(t))

    def _run_doctor(self):
        if self.upstream is None:
            messagebox.showerror("Freefall", "The bundled Freefall client was not found.")
            return
        self._show_page("general")
        self._expand_log()
        self._log("Running doctor (system check)…")
        def work():
            python = str(self.upstream / "python" / "bin" / "python3")
            try:
                proc = subprocess.Popen(
                    [python, "-I", "-c",
                     'import sys; from freefall.cli import main; '
                     'sys.argv[0] = "freefall-brain"; sys.exit(main())', "doctor"],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                    env=self._env_for_brain(self.provider_var.get().strip() or "fake:demo"))
                self._pump(proc, "[doctor]")
                self._log(f"Doctor finished (exit {proc.wait()}).")
            except Exception as exc:
                self._log(f"Doctor error: {exc}")
        threading.Thread(target=work, daemon=True).start()

    # ---------- gui.8 feature methods ----------
    def _banner(self, text):
        if hasattr(self, "banner"):
            self.banner.configure(text=text, pady=6 if text else 0)
            if text:
                self.banner.pack(fill="x", pady=(8, 0),
                                 before=self.history_frame)
            else:
                self.banner.pack_forget()

    def _voice_warning(self):
        if not hasattr(self, "voice_warn"):
            return
        warn = ""
        if self.stt_var.get() == "cloud" and not self.key_var.get().strip():
            warn = ("⚠ Cloud speech recognition has no key yet — push-to-talk is OFF "
                    "until you add a key in Models. On-device recognition works now.")
        self.voice_warn.configure(text=warn)

    def _port_busy(self):
        sock = socket.socket(); sock.settimeout(0.4)
        busy = sock.connect_ex(("127.0.0.1", BRAIN_PORT)) == 0
        sock.close()
        return busy and not self.running

    def _capture_preflight(self, demo):
        if demo:
            return
        session = os.environ.get("XDG_SESSION_TYPE", "unknown")
        wayland = bool(os.environ.get("WAYLAND_DISPLAY"))
        pipewire = bool(shutil.which("pipewire")) or Path(
            "/usr/lib/x86_64-linux-gnu/libpipewire-0.3.so.0").exists()
        self._log(f"[preflight] session={session} wayland={wayland} pipewire={pipewire}")
        if wayland:
            self._log("[preflight] Wayland: approve the ScreenCast portal picker when "
                      "it appears; if capture says 'no frame from the compositor', "
                      "install xdg-desktop-portal + PipeWire, or log into an X11 session.")
        if not pipewire:
            self._log("[preflight] PipeWire library not found: "
                      "sudo apt install libpipewire-0.3-0t64")

    def _budget_exceeded(self):
        try:
            cap = float(self.budget_var.get() or 0)
        except ValueError:
            cap = 0
        self._spend_rollover()
        return cap > 0 and self.spend_today >= cap

    def _spend_rollover(self):
        today = time.strftime("%Y-%m-%d")
        if self.spend_date != today:
            self.spend_date, self.spend_today = today, 0.0

    def _spend_add(self, amount):
        self._spend_rollover()
        self.spend_today += amount
        self._spend_refresh()
        self._save_settings()

    def _spend_refresh(self):
        if hasattr(self, "spend_label"):
            cap = self.budget_var.get().strip() or "0"
            self.spend_label.configure(
                text=f"Spend today: ${self.spend_today:.2f} (cap ${cap}; 0 = no cap)")

    def _maybe_fallback(self, demo, text, provider, mode, private, attempt):
        fb = self.fallback_var.get().strip() if hasattr(self, "fallback_var") else ""
        if demo or attempt > 0 or not fb or fb == provider:
            return False
        self._log(f"[fallback] Provider {provider} failed — retrying once with {fb}.")
        self._retrying = True
        try:
            self._run_worker(demo, text, fb, mode, private, _attempt=1)
        finally:
            self._retrying = False
        return True

    # queue #142
    def _queue_add(self):
        text = self.command_text()
        if text:
            self.queue.append(text)
            self._queue_refresh()
            self._log(f"[queue] Queued ({len(self.queue)} waiting): {text}")

    def _queue_refresh(self):
        if hasattr(self, "queue_label"):
            self.queue_label.configure(
                text=f"{len(self.queue)} queued" if self.queue else "")

    # routines #1896 + schedule #140
    def _routine_save(self):
        name = self.routine_name_var.get().strip()
        text = self.command_text()
        if not name or not text:
            messagebox.showinfo("Routine", "Type a routine name and a command first.")
            return
        self.routines[name] = text
        self.routine_pick.configure(values=sorted(self.routines))
        self.routine_pick_var.set(name)
        self._save_settings()
        self._log(f"[routine] Saved '{name}': {text}")

    def _routine_run(self):
        name = self.routine_pick_var.get().strip()
        if name in self.routines:
            self._fill_command(self.routines[name])
            self._on_run()
        else:
            messagebox.showinfo("Routine", "Pick a saved routine first.")

    def _routine_schedule(self):
        name = self.routine_pick_var.get().strip()
        if name not in self.routines:
            messagebox.showinfo("Schedule", "Save/pick a routine first.")
            return
        try:
            minutes = max(1, int(self.schedule_var.get()))
        except ValueError:
            minutes = 30
        self._log(f"[schedule] '{name}' will run in {minutes} min (this window open).")
        self.after(minutes * 60_000, self._routine_run)
        # also export a systemd user timer for when the GUI is closed
        try:
            unit_dir = Path.home() / ".config" / "systemd" / "user"
            unit_dir.mkdir(parents=True, exist_ok=True)
            safe = re.sub(r"[^A-Za-z0-9_-]", "-", name)
            (unit_dir / f"freefall-routine-{safe}.service").write_text(
                "[Unit]\nDescription=Freefall routine " + name + "\n[Service]\n"
                "ExecStart=/usr/bin/env true # replace with your Freefall AppImage "
                "--command \"" + self.routines[name].replace('"', "'") + "\"\n")
            (unit_dir / f"freefall-routine-{safe}.timer").write_text(
                "[Unit]\nDescription=Run Freefall routine " + name + "\n[Timer]\n"
                f"OnUnitActiveSec={minutes}min\nPersistent=true\n"
                "[Install]\nWantedBy=timers.target\n")
            self._log(f"[schedule] systemd user timer exported: "
                      f"freefall-routine-{safe}.timer (edit ExecStart, then "
                      f"systemctl --user enable --now freefall-routine-{safe}.timer)")
        except Exception as exc:
            self._log(f"[schedule] timer export failed: {exc}")

    # receipt #144 / diagnostics #153 / copy #129
    def _redact(self, text):
        key = self.key_var.get().strip() if hasattr(self, "key_var") else ""
        if key:
            text = text.replace(key, "[redacted]")
        return re.sub(r"(?i)(api[_-]?key|token|secret|password)\S*\s*[:=]\s*\S+",
                      r"\1=[redacted]", text)

    def _export_receipt(self):
        if not self.last_run:
            messagebox.showinfo("Export receipt", "Run something first — then export its receipt.")
            return
        dest = Path.home() / "Downloads" / (
            "freefall-receipt-" + time.strftime("%Y%m%d-%H%M%S") + ".html")
        dest.parent.mkdir(parents=True, exist_ok=True)
        r = self.last_run
        rows = "".join(f"<tr><td>{k}</td><td>{v}</td></tr>" for k, v in r.items())
        log = self._redact("\n".join(self._run_lines))
        dest.write_text("<h1>Freefall run receipt</h1><table>" + rows +
                        "</table><h2>Activity</h2><pre>" + log + "</pre>")
        self._log(f"[receipt] Saved {dest}")
        messagebox.showinfo("Export receipt", f"Saved:\n{dest}")

    def _export_diagnostics(self):
        dest = Path.home() / "Downloads" / (
            "freefall-diagnostics-" + time.strftime("%Y%m%d-%H%M%S") + ".zip")
        dest.parent.mkdir(parents=True, exist_ok=True)
        info = {
            "gui_version": VERSION,
            "session_type": os.environ.get("XDG_SESSION_TYPE", ""),
            "wayland": bool(os.environ.get("WAYLAND_DISPLAY")),
            "desktop": os.environ.get("XDG_CURRENT_DESKTOP", ""),
            "provider": self.provider_var.get(),
            "mode": self.mode_var.get(),
            "upstream_found": bool(self.upstream),
            "port_8765_busy": self._port_busy(),
        }
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("info.json", json.dumps(info, indent=2))
            z.writestr("activity.log", self._redact("\n".join(self._run_lines)))
            settings = {k: v for k, v in info.items()}
            z.writestr("settings-redacted.json", json.dumps(settings, indent=2))
        self._log(f"[diagnostics] Bundle saved (secrets removed): {dest}")
        messagebox.showinfo("Export diagnostics", f"Saved:\n{dest}\nAttach it to a bug report.")

    def _copy_result(self):
        data = {"command": (self.last_run or {}).get("command", ""),
                "replies": self._say_lines,
                "steps": self._tutor_steps}
        self.clipboard_clear()
        self.clipboard_append(json.dumps(data, indent=2))
        self._log("[copy] Last result copied as JSON (replies + steps).")

    # undo #133 / region #122 / tutor #160
    def _undo(self):
        tool = shutil.which("xdotool") or shutil.which("ydotool")
        if tool:
            subprocess.Popen([tool, "key", "ctrl+z"] if "xdotool" in tool
                             else [tool, "key", "29:1", "44:1", "44:0", "29:0"])
            self._log("[undo] Sent Ctrl+Z to the focused app.")
        else:
            self._fill_command("Undo the last thing you typed or changed, then stop.")
            self._log("[undo] No xdotool/ydotool found — filled an undo command; "
                      "review it and press Run.")

    def _ask_region(self):
        dest = Path.home() / "Pictures" / "freefall-region.png"
        dest.parent.mkdir(parents=True, exist_ok=True)
        cmd = None
        if shutil.which("gnome-screenshot"):
            cmd = ["gnome-screenshot", "-a", "-f", str(dest)]
        elif shutil.which("scrot"):
            cmd = ["scrot", "-s", str(dest)]
        elif shutil.which("grim") and shutil.which("slurp"):
            cmd = ["sh", "-c", f'grim -g "$(slurp)" {dest}']
        if not cmd:
            messagebox.showinfo("Ask about a region",
                "Install gnome-screenshot, scrot, or grim+slurp to select a region.")
            return
        self._log("[region] Select an area of the screen…")
        def work():
            subprocess.run(cmd, check=False)
            if dest.exists():
                self.after(0, lambda: self._fill_command(
                    f"Look at the selected region saved at {dest} and describe it."))
                self._log(f"[region] Saved {dest}; command filled — press Run.")
        threading.Thread(target=work, daemon=True).start()

    def _tutor_next(self):
        if not self._tutor_steps:
            self._log("[tutor] No guide steps yet — run in Guide mode with Tutor on.")
            return
        step = self._tutor_steps.pop(0)
        self._banner(f"Tutor: {step}  ({len(self._tutor_steps)} steps left)")
        self._log(f"[tutor] {step}")

    # confirmation F8/F9 #2551
    def _confirm_dialog(self, text):
        if self._confirm_win is not None:
            return
        win = tk.Toplevel(self)
        win.title("Confirm")
        win.configure(bg=CARD)
        self._confirm_win = win
        tk.Label(win, text=text, bg=CARD, fg=INK, wraplength=420, justify="left",
                 font=(BODY, 11)).pack(padx=20, pady=(18, 8))
        row = tk.Frame(win, bg=CARD)
        row.pack(padx=20, pady=(4, 18))
        PillButton(row, "Approve (F8)", lambda: self._confirm_answer(True),
                   width=150, height=42, font=(SEMIBOLD, 10), bg=CARD).pack(side="left")
        PillButton(row, "Deny (F9)", lambda: self._confirm_answer(False),
                   width=130, height=42, style="ghost", fg=RED,
                   font=(SEMIBOLD, 10), bg=CARD).pack(side="left", padx=10)
        win.bind_all("<F8>", lambda _e: self._confirm_answer(True))
        win.bind_all("<F9>", lambda _e: self._confirm_answer(False))

    def _confirm_answer(self, approved):
        if self._confirm_win is None:
            return
        self._log(f"[confirm] {'Approved (F8)' if approved else 'Denied (F9)'} by user.")
        if not approved:
            self._stop_processes()
            self._banner("Stopped — press Run to resume.")
        self._confirm_win.destroy()
        self._confirm_win = None

    # speech #161 #149
    def _speak(self, text):
        first = re.split(r"(?<=[.!?])\s+", text.strip())[0]
        self._stop_speech()
        for tool, args in [("spd-say", [first]), ("espeak-ng", [first]),
                           ("espeak", [first])]:
            if shutil.which(tool):
                self._speech_proc = subprocess.Popen([tool] + args)
                return
        self._log("[voice] No spd-say/espeak-ng found — install speech-dispatcher "
                  "to hear replies.")

    def _stop_speech(self):
        if self._speech_proc and self._speech_proc.poll() is None:
            self._speech_proc.terminate()
        self._speech_proc = None
        if shutil.which("spd-say"):
            subprocess.run(["spd-say", "-C"], check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # language/accessibility/desktop handler
    def _set_language(self):
        self.language = self.language_var.get()
        self._draw_nav()
        self._set_status(STRINGS.get(self.language, {}).get("ready", "Ready"), GREEN)
        self._save_settings()
        self._log(f"[i18n] Language: {self.language} (nav/status; full strings rolling out)")

    def _text_scale(self, delta):
        self.text_scale = max(-2, min(4, self.text_scale + delta))
        self.log.configure(font=(MONO, 9 + self.text_scale))
        self.command.configure(font=(BODY, 13 + self.text_scale))

    def _install_desktop_handler(self):
        dest = (Path.home() / ".local" / "share" / "applications"
                / "freefall-gui.desktop")
        dest.parent.mkdir(parents=True, exist_ok=True)
        exe = os.environ.get("APPIMAGE", sys.argv[0])
        dest.write_text(
            "[Desktop Entry]\nType=Application\nName=Freefall\n"
            f"Exec={exe} %u\nMimeType=x-scheme-handler/freefall;\n"
            "Categories=Utility;\nTerminal=false\n")
        self._log(f"[deep-link] Handler installed: {dest} "
                  "(freefall://run?command=... now prefills the command)")
        messagebox.showinfo("freefall:// handler", f"Installed:\n{dest}")

    def _on_mode_change(self):
        hint = dict((v, h) for v, _, h in MODES)[self.mode_var.get()]
        if hasattr(self, "mode_hint"):
            self.mode_hint.configure(text=hint)
        if hasattr(self, "safety_mode_hint"):
            self.safety_mode_hint.configure(text=hint)
        if hasattr(self, "segmented"):
            self.segmented.set_selected(self.mode_var.get())
        for value, card in getattr(self, "mode_btns", {}).items():
            card.set_selected(value == self.mode_var.get())

    def _on_preset_change(self, _event=None):
        for label, spec, key_env, base_url in PROVIDER_PRESETS:
            if label == self.preset_var.get():
                if spec:
                    self.provider_var.set(spec)
                if base_url:
                    self.base_url_var.set(base_url)
                self.key_hint.configure(
                    text=f"Saved nowhere; passed as {key_env}." if key_env
                    else "Not needed for this choice.")
                break
        self._voice_warning()

    def _load_settings(self):
        try:
            data = json.loads(settings_path().read_text())
        except Exception:
            return
        self.onboarded = bool(data.get("onboarded"))
        if data.get("mode") in dict((v, 1) for v, _, _ in MODES):
            self.mode_var.set(data["mode"])
            self._on_mode_change()
        self.private_var.set(data.get("private", ""))
        self.base_url_var.set(data.get("base_url", ""))
        self.history = [h for h in data.get("history", []) if isinstance(h, str)][:8]
        self._refresh_history()
        self.routines = data.get("routines", {}) if isinstance(data.get("routines"), dict) else {}
        self.routine_pick.configure(values=sorted(self.routines))
        self.fallback_var.set(data.get("fallback", ""))
        self.budget_var.set(str(data.get("budget", "0")))
        self.never_touch_var.set(data.get("never_touch") or NEVER_TOUCH_DEFAULT)
        self.live_provider_var.set(data.get("live_provider", "gemini-live"))
        self.stt_var.set(data.get("stt", "on-device"))
        self.speak_var.set(bool(data.get("speak", False)))
        self.confirm_unavailable_var.set(bool(data.get("confirm_unavailable", False)))
        self.terminal_fg_var.set(bool(data.get("terminal_fg", True)))
        self.tutor_var.set(bool(data.get("tutor", False)))
        self.language = data.get("language", "en")
        if bool(data.get("sidebar_collapsed")) != self.sidebar_collapsed:
            self.sidebar_collapsed = bool(data.get("sidebar_collapsed"))
            self._build_sidebar()
        self.language_var.set(self.language)
        self.spend_date = data.get("spend_date", "")
        self.spend_today = float(data.get("spend_today", 0) or 0)
        self._spend_refresh()
        self._voice_warning()
        self._draw_nav()
        if data.get("provider"):
            self.provider_var.set(data["provider"])
        if data.get("preset") in [p[0] for p in PROVIDER_PRESETS]:
            self.preset_var.set(data["preset"])
            self._on_preset_change()
            if data.get("provider"):
                self.provider_var.set(data["provider"])

    def _save_settings(self):
        try:
            path = settings_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({
                "mode": self.mode_var.get(),
                "private": self.private_var.get(),
                "provider": self.provider_var.get(),
                "preset": self.preset_var.get(),
                "onboarded": bool(getattr(self, "onboarded", False)),
                "base_url": self.base_url_var.get().strip(),
                "history": getattr(self, "history", [])[:8],
                "routines": getattr(self, "routines", {}),
                "fallback": self.fallback_var.get().strip(),
                "budget": self.budget_var.get().strip(),
                "never_touch": self.never_touch_var.get().strip(),
                "live_provider": self.live_provider_var.get(),
                "stt": self.stt_var.get(),
                "speak": bool(self.speak_var.get()),
                "confirm_unavailable": bool(self.confirm_unavailable_var.get()),
                "terminal_fg": bool(self.terminal_fg_var.get()),
                "tutor": bool(self.tutor_var.get()),
                "language": getattr(self, "language", "en"),
                "sidebar_collapsed": bool(getattr(self, "sidebar_collapsed", False)),
                "spend_date": getattr(self, "spend_date", ""),
                "spend_today": getattr(self, "spend_today", 0.0),
            }, indent=2))
        except Exception:
            pass

    def _on_demo(self):
        self.preset_var.set(PROVIDER_PRESETS[0][0])
        self.provider_var.set("fake:demo")
        self.mode_var.set("dry-run")
        self._on_mode_change()
        if not self.command_text():
            self._fill_command("hi")
        self._start(demo=True)

    def _on_run(self):
        provider = self.provider_var.get().strip()
        demo = provider.startswith("fake:")
        if not demo and not self.consent_var.get():
            messagebox.showinfo(
                "One tick first",
                "Tick the consent box so Freefall may send your screen and request "
                "to the model provider you chose. Or run the offline demo, which sends nothing.")
            return
        self._start(demo=demo)

    def _start(self, demo: bool):
        if self.running:
            return
        if self.upstream is None:
            messagebox.showerror("Freefall", "The bundled Freefall client was not found.")
            return
        text = self.command_text()
        if not text:
            messagebox.showinfo("Freefall", "Type what you want Freefall to do first.")
            return
        provider = self.provider_var.get().strip() or "fake:demo"
        if provider.endswith(":"):
            messagebox.showinfo("Freefall", "Finish the model name after the colon, "
                                            "for example openai:your-model.")
            return
        mode = self.mode_var.get()
        private = self.private_var.get().strip()
        if mode == "background" and not private:
            messagebox.showinfo("Freefall", "Background mode acts inside one app — "
                                            "name it in Safety → Private app.")
            return
        blocked = [b.strip().lower() for b in self.never_touch_var.get().split(",") if b.strip()]
        if private.lower() in blocked or any(b in text.lower() for b in blocked):
            self._banner(f"Refused: never-touch app ({private or 'named in command'}).")
            self._log("[safety] Refused: never-touch app list match.")
            return
        if (mode == "background" and self.terminal_fg_var.get()
                and private.lower() in TERMINAL_APPS):
            self._banner("Refused: terminals are foreground-only (Safety setting).")
            self._log("[safety] Background mode refused for terminal app; "
                      "use Guide/Dry-run or untick the guard in Safety.")
            return
        if not demo and self._budget_exceeded():
            self._banner("Daily budget reached — raise it in Models or wait until tomorrow.")
            self._log("[spend] Run blocked by daily budget cap.")
            return
        if self._port_busy():
            self._banner(f"Port {BRAIN_PORT} is already in use by another app — "
                         "close it (Docker Desktop also uses 8765) and retry.")
            self._log(f"[preflight] Port {BRAIN_PORT} busy; not starting a second brain.")
            return
        self._capture_preflight(demo)
        ctx = self.context_var.get().strip()
        if ctx:
            text = text + "\n\nContext (selected text):\n" + ctx
        if (not demo and self.confirm_unavailable_var.get()
                and provider.split(":")[0].lower() in LOCAL_VENDORS):
            if not messagebox.askyesno("Confirm",
                    "Risk decider may be unavailable with a local provider. Run anyway?"):
                return
        self.history = [text] + [h for h in getattr(self, "history", []) if h != text]
        self.history = self.history[:8]
        self._refresh_history()
        self._save_settings()
        self._stop_speech()
        self._run_lines = []
        self._say_lines = []
        self._tutor_steps = []
        self.last_run = {"command": text, "mode": mode, "provider": provider,
                         "private": private, "started": time.strftime("%Y-%m-%d %H:%M:%S")}
        self._banner("")
        self._expand_log()
        self.running = True
        self.run_btn.configure(state="disabled")
        self.demo_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self._set_status("Working…", AMBER)
        threading.Thread(target=self._run_worker, args=(demo, text, provider, mode, private),
                         daemon=True).start()

    def _env_for_brain(self, provider: str) -> dict:
        env = dict(os.environ)
        env["PYTHONNOUSERSITE"] = "1"
        key = self.key_var.get().strip()
        vendor = provider.split(":", 1)[0].lower()
        if vendor in LOCAL_VENDORS:
            # #1220: a local model must never inherit hosted keys from the shell.
            for name in HOSTED_KEY_ENVS:
                env.pop(name, None)
        key_env = KEY_ENV_BY_VENDOR.get(vendor)
        if key and key_env:
            env[key_env] = key
        base_url = self.base_url_var.get().strip() if hasattr(self, "base_url_var") else ""
        if base_url and vendor in ("openai-compatible", "lmstudio", "vllm", "ollama"):
            env[f"FREEFALL_{vendor.upper().replace('-', '_')}_BASE_URL"] = base_url
        return env

    def _pump(self, proc, prefix):
        try:
            for line in proc.stdout:
                line = line.rstrip()
                self._run_lines.append(f"{prefix} {line}")
                self._log(f"{prefix} {line}")
                self._observe_line(line)
        except Exception:
            pass

    def _observe_line(self, line):
        low = line.lower()
        m = re.search(r"(?:cost|spend|charged)[^$0-9]*\$\s*([0-9]+(?:\.[0-9]+)?)", low)
        if not m:
            m = re.search(r"\$\s*([0-9]+(?:\.[0-9]+)?)\s*(?:usd|cost|charged)", low)
        if m:
            self.after(0, lambda v=float(m.group(1)): self._spend_add(v))
        if "say:" in low:
            text = line.split("say:", 1)[1].strip()
            self._say_lines.append(text)
            if getattr(self, "speak_var", None) and self.speak_var.get():
                self.after(0, lambda t=text: self._speak(t))
        if re.match(r"(?i)\s*(step\s+\d+|\d+[.)])\s+", line):
            self._tutor_steps.append(line.strip())
        if ("confirm" in low or "approve" in low) and "?" in line:
            self.after(0, lambda t=line: self._confirm_dialog(t))

    def _wait_listening(self, timeout=20.0) -> bool:
        import time
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.brain_proc and self.brain_proc.poll() is not None:
                return False
            sock = socket.socket()
            sock.settimeout(0.3)
            try:
                if sock.connect_ex(("127.0.0.1", BRAIN_PORT)) == 0:
                    return True
            finally:
                sock.close()
            time.sleep(0.15)
        return False

    def _run_worker(self, demo, text, provider, mode, private, _attempt=0):
        upstream = self.upstream
        python = str(upstream / "python" / "bin" / "python3")
        client = str(upstream / "usr" / "bin" / "freefall-linux")
        try:
            self._log(f"Starting brain (provider={provider})…")
            brain_cmd = [python, "-I", "-c",
                         'import sys; from freefall.cli import main; '
                         'sys.argv[0] = "freefall-brain"; sys.exit(main())',
                         "serve", "--host", "127.0.0.1", "--port", str(BRAIN_PORT),
                         "--provider", provider, "--only-named-hosted"]
            if demo or provider.split(":")[0].lower() in LOCAL_VENDORS:
                brain_cmd += ["--decider", "local"]  # #1220
            self.brain_proc = subprocess.Popen(
                brain_cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, env=self._env_for_brain(provider), start_new_session=True)
            threading.Thread(target=self._pump, args=(self.brain_proc, "[brain]"), daemon=True).start()
            if not self._wait_listening():
                self._log("The brain did not start. Check the model name and key above.")
                self._stop_processes()
                if self._maybe_fallback(demo, text, provider, mode, private, _attempt):
                    return
                return
            self._log("Brain listening on 127.0.0.1:8765.")
            client_cmd = [client, "--mode", mode, "--text", text]
            if demo:
                client_cmd.append("--fake")
            else:
                client_cmd.append("--yes")
            if private:
                client_cmd += ["--private", private]
            self._log("Running: " + " ".join(client_cmd[1:]))
            self.client_proc = subprocess.Popen(
                client_cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, start_new_session=True)
            self._pump(self.client_proc, "[client]")
            code = self.client_proc.wait()
            self._log(f"Client finished (exit {code}).")
            joined = "\n".join(self._run_lines).lower()
            provider_failed = any(w in joined for w in
                                  ("429", "rate limit", "rate-limit", "provider error"))
            if provider_failed and self._maybe_fallback(
                    demo, text, provider, mode, private, _attempt):
                return
            if code == 0 and not demo and not any(
                    w in joined for w in ("session", "frame", "say:")):
                # #793: exit 0 but nothing was captured
                self.after(0, lambda: self._banner(
                    "No frame was captured — check the portal/PipeWire hints in Activity."))
                self._log("[capture] Client exited 0 with no frame/session: capture "
                          "likely failed silently. On Wayland approve the ScreenCast "
                          "picker; install libpipewire-0.3-0t64; try X11 session.")
            if code != 0:
                self._log("If that mentions libpipewire, install PipeWire's library, "
                          "e.g. on Ubuntu/Debian: sudo apt install libpipewire-0.3-0t64")
        except Exception as exc:
            self._log(f"Error: {exc}")
        finally:
            if not getattr(self, "_retrying", False):
                self._stop_processes()
                self.after(0, self._run_finished)

    def _stop_processes(self):
        for proc in (self.client_proc, self.brain_proc):
            if proc and proc.poll() is None:
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                except Exception:
                    try:
                        proc.terminate()
                    except Exception:
                        pass
        self.client_proc = None
        self.brain_proc = None

    def _run_finished(self):
        self.running = False
        self.run_btn.configure(state="normal")
        self.demo_btn.configure(state="normal")
        self.stop_btn.configure(state="disabled")
        if self.last_run is not None:
            self.last_run["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
            self.last_run["say"] = list(self._say_lines)
        self._set_status(STRINGS.get(self.language, {}).get("ready", "Ready"), GREEN)
        if self.queue:
            nxt = self.queue.pop(0)
            self._queue_refresh()
            self._log(f"[queue] Next queued request: {nxt}")
            self._fill_command(nxt)
            self.after(400, self._on_run)

    def _on_stop(self):
        self._log("Stopping…")
        self._stop_speech()
        self._stop_processes()
        self._banner("Stopped — press Run to resume.")
        self._set_status("Stopped", RED)

    def _on_close(self):
        self._save_settings()
        self._stop_processes()
        self.destroy()


def main() -> int:
    if "--version" in sys.argv:
        print(f"Freefall GUI {VERSION} (upstream Freefall 0.3.0, MIT)")
        return 0
    app = FreefallGUI()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
