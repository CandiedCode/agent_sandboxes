"""Post-render step for 1-openshell.d2, run by `make diagrams/steps` on the rendered SVG.

The route coordinates below match the current layout: if 1-openshell.d2 moves a shape,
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
    # Supervisor -> External services: up, right, up into the bottom of the group.
    svg = merge(
        svg,
        ["M 739 282.5 L 739 172 S 739 162 749 162 L 1036.5 162"],
        "M 1040 158.5 L 1040 137",
        "M 739 282.5 L 739 172 S 739 162 749 162 L 1040 162 L 1040 137",
    )
    # API Server -> Durable state: left, down the inside of the Gateway box, right.
    svg = merge(
        svg,
        ["M 83 295 L 63 295", "M 60 298 L 60 491"],
        "M 63 512 L 81 512",
        "M 83 295 L 70 295 S 60 295 60 305 L 60 485 S 60 495 70 495 L 81 495",
    )
    path.write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
