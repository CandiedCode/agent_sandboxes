"""Post-render step for 2-hermes.d2, run by `make diagrams/steps` on the rendered SVG.

The route coordinates below match the current layout: if 2-hermes.d2 moves a shape,
this script fails (assert) instead of drawing a line in the wrong place; update them then.
"""

import pathlib
import re
import sys


def merge(svg: str, first_pieces: list[str], last_piece: str, route: str) -> str:
    """Replace a connection drawn in several pieces with one path along a route.

    Args:
        svg: The rendered SVG.
        first_pieces: The "d" of each piece to delete; each must occur exactly once.
        last_piece: The "d" of the piece that carries the arrowhead; its path gets the route.
        route: The "d" of the merged path.

    Returns:
        The SVG with the pieces merged.
    """
    for d in first_pieces:
        svg, n = re.subn(r'<path d="' + re.escape(d) + r'"[^>]*/>', "", svg)
        assert n == 1, d
    svg, n = re.subn(r'<path d="' + re.escape(last_piece) + '"', '<path d="' + route + '"', svg)
    assert n == 1, last_piece
    return svg


def main() -> None:
    """Merge the routes below in the SVG named on the command line, in place."""
    path = pathlib.Path(sys.argv[1])
    svg = path.read_text(encoding="utf-8")
    # Tool backends -> supervisor: one straight line through the waypoint.
    svg = merge(
        svg,
        ["M 802 595 L 836.5 595"],
        "M 842.481701 597.013594 L 876.740257 643.570093",
        "M 802 595 L 874.5 595",
    )
    path.write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
