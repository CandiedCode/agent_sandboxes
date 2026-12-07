# Post-render step for 2-hermes.d2, run by `make diagrams/steps` on the rendered SVG.
# The route coordinates below match the current layout: if 2-hermes.d2 moves a shape,
# this script fails (assert) instead of drawing a line in the wrong place; update them then.
import re
import sys

p = sys.argv[1]
s = open(p).read()


def merge(first_pieces, last_piece, route):
    global s
    for d in first_pieces:
        s, n = re.subn(r'<path d="' + re.escape(d) + r'"[^>]*/>', "", s)
        assert n == 1, d
    s, n = re.subn(
        r'<path d="' + re.escape(last_piece) + '"', '<path d="' + route + '"', s
    )
    assert n == 1, last_piece


# Tool backends -> supervisor: one straight line through the waypoint.
merge(
    ["M 802 595 L 836.5 595"],
    "M 842.481701 597.013594 L 876.740257 643.570093",
    "M 802 595 L 874.5 595",
)
open(p, "w").write(s)
