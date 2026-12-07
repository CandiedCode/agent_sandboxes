# Post-render step for 1-openshell.d2, run by `make diagrams/steps` on the rendered SVG.
# The route coordinates below match the current layout: if 1-openshell.d2 moves a shape,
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


# Supervisor -> External services: up, right, up into the bottom of the group.
merge(
    ["M 739 282.5 L 739 172 S 739 162 749 162 L 1036.5 162"],
    "M 1040 158.5 L 1040 137",
    "M 739 282.5 L 739 172 S 739 162 749 162 L 1040 162 L 1040 137",
)
# API Server -> Durable state: left, down the inside of the Gateway box, right.
merge(
    ["M 83 295 L 63 295", "M 60 298 L 60 491"],
    "M 63 512 L 81 512",
    "M 83 295 L 70 295 S 60 295 60 305 L 60 485 S 60 495 70 495 L 81 495",
)
open(p, "w").write(s)
