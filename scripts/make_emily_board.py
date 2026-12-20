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
for a, b in pairs:
    assert t.count(a) == 1, a
    t = t.replace(a, b)
t = t.replace('<a href="board.html" style="flex: none;', '<a href="emily.html" style="flex: none;', 1) if 'href="emily.html"' not in t else t
(root / "emily.html").write_text(t)
print("emily.html built", len(t))
