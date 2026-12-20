#!/usr/bin/env python3
"""Build emily.html (Emily's Accounting Board) from board.html.

Same board, same Bolt, same panels; it always opens the board named
"Emily Glasser". Run after every board.html change:  python3 scripts/make_emily_board.py
"""
import pathlib
root = pathlib.Path(__file__).resolve().parent.parent
t = (root / "board.html").read_text()
pairs = [
    ("<title>My Board (beta) - Paragon Team Hub</title>", "<title>Accounting Board - Paragon Team Hub</title>"),
    ("let first=me;", "let first=\"Emily Glasser\";"),
]
# Emily's sections replace the PM sections (keep every other line of board.html the same)
i = t.index("const CATS=[")
j = t.index("];", i) + 2
t = t[:i] + """const CATS=[
 {k:"req",n:"Requests from PMs",chip:"New Requests",ic:"i-useradd"},
 {k:"draw",n:"Owner Draws and Distributions",chip:"Owner Draws",ic:"i-coins"},
 {k:"bill",n:"Vendor Bills and Payments",chip:"Vendor Bills",ic:"i-doc"},
 {k:"dep",n:"Deposits and Receipts",chip:"Deposits",ic:"i-calc"},
 {k:"tchg",n:"Tenant Charges and Credits",chip:"Tenant Charges",ic:"i-house"},
 {k:"sdep",n:"Security Deposits",chip:"Security Deposits",ic:"i-renew"},
 {k:"month",n:"Month-End and Reconciliation",chip:"Month-End",ic:"i-calc"},
 {k:"waitpm",n:"Waiting on a PM",chip:"Waiting on a PM",ic:"i-chat"},
 {k:"acct",n:"Other Accounting",chip:"Other",ic:"i-calc"}
];""" + t[j:]
for a, b in pairs:
    assert t.count(a) == 1, a
    t = t.replace(a, b)
t = t.replace('<a href="board.html" style="flex: none;', '<a href="emily.html" style="flex: none;', 1) if 'href="emily.html"' not in t else t
(root / "emily.html").write_text(t)
print("emily.html built", len(t))
