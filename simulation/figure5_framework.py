#!/usr/bin/env python3
"""
Figure 4: Participation-structure moderation framework.

Classical IS-journal moderation diagram. Layout principle:

  - Three boxes on the right: governance outcomes (Y1..Y3).
  - One box on the left: the reputation governance mechanism (X).
  - Three solid arrows X --> Yi, with proposition labels P1, P2, P3.
  - One moderator box (DCR) sitting in the upper centre.
  - Two dashed L-shaped routes from DCR that drop straight down on the
    far right, beside the outcome column, and then turn left to land on
    the P1 and P2 causal paths from the OUTSIDE of the figure. This
    avoids any visual crossing with the other causal paths or boxes,
    which is the standard requirement for a clean moderation diagram.
"""

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Rectangle
from matplotlib.path import Path as MplPath
from matplotlib.patches import PathPatch

OUT = Path(__file__).parent / "figure5_framework.png"


plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "font.size": 11,
})


BORDER = "#000000"
ARROW_LW = 1.0
BORDER_LW = 1.0


def add_box(ax, cx, cy, w, h, lines, *, fontsize=11, weight="normal"):
    rect = Rectangle(
        (cx - w / 2, cy - h / 2),
        w, h,
        facecolor="white",
        edgecolor=BORDER,
        linewidth=BORDER_LW,
        zorder=2,
    )
    ax.add_patch(rect)
    if isinstance(lines, str):
        lines = [lines]
    n = len(lines)
    line_h = 0.27
    total_h = (n - 1) * line_h
    for i, line in enumerate(lines):
        y = cy + total_h / 2 - i * line_h
        ax.text(cx, y, line, ha="center", va="center",
                fontsize=fontsize, fontweight=weight,
                color=BORDER, zorder=3)


def add_arrow(ax, x1, y1, x2, y2, *, dashed=False, lw=ARROW_LW):
    style = (0, (3, 2)) if dashed else "-"
    a = FancyArrowPatch(
        (x1, y1), (x2, y2),
        arrowstyle="-|>",
        mutation_scale=12,
        color=BORDER,
        linewidth=lw,
        linestyle=style,
        shrinkA=0, shrinkB=0,
        zorder=1,
    )
    ax.add_patch(a)


def add_l_route(ax, points, *, dashed=True, lw=ARROW_LW):
    """Draw a multi-segment polyline ending in an arrowhead.

    The last segment carries the arrowhead; preceding segments are drawn
    as plain lines (dashed if requested) so the elbow joints look clean.
    """
    style = (0, (3, 2)) if dashed else "-"
    # All segments except the last as plain lines
    for (x1, y1), (x2, y2) in zip(points[:-2], points[1:-1]):
        ax.plot([x1, x2], [y1, y2], color=BORDER,
                linewidth=lw, linestyle=style, solid_capstyle="butt",
                zorder=1)
    # Last segment as an arrow
    (x1, y1), (x2, y2) = points[-2], points[-1]
    add_arrow(ax, x1, y1, x2, y2, dashed=dashed, lw=lw)


def label_with_halo(ax, x, y, text, *, fontsize=10.5,
                    weight="bold", italic=False, padx=0.18, color=BORDER):
    style = "italic" if italic else "normal"
    ax.text(x, y, text, ha="center", va="center",
            fontsize=fontsize, fontweight=weight,
            fontstyle=style, color=color,
            bbox=dict(boxstyle=f"round,pad={padx}", facecolor="white",
                      edgecolor="none"),
            zorder=4)


def main() -> None:
    fig_w, fig_h = 9.4, 5.6
    fig, ax = plt.subplots(figsize=(fig_w, fig_h))
    ax.set_xlim(0, fig_w)
    ax.set_ylim(0, fig_h)
    ax.set_aspect("equal")
    ax.axis("off")

    # ----- Geometry (single grid for alignment) -----
    iv_cx, iv_cy = 1.55, 2.80
    iv_w, iv_h = 2.30, 1.10

    out_cx = 6.10
    out_w, out_h = 3.00, 0.78
    y_top = 4.30
    y_mid = 2.80
    y_bot = 1.30

    mod_cx, mod_cy = 4.05, 5.05
    mod_w, mod_h = 2.80, 0.55

    # Right-side rail x for the L-route (well clear of the outcome boxes)
    rail_x = out_cx + out_w / 2 + 0.55  # to the right of the outcome column

    # ----- Boxes -----
    add_box(ax, iv_cx, iv_cy, iv_w, iv_h,
            ["Reputation", "governance", "mechanism"],
            fontsize=11.5, weight="bold")

    add_box(ax, out_cx, y_top, out_w, out_h,
            "Redistribution of voting power")
    add_box(ax, out_cx, y_mid, out_w, out_h,
            r"Sensitivity to decay  $\tau$")
    add_box(ax, out_cx, y_bot, out_w, out_h,
            "Resistance to attacker capture")

    add_box(ax, mod_cx, mod_cy, mod_w, mod_h,
            "Delegate concentration ratio",
            weight="bold")

    # ----- Solid causal arrows -----
    iv_right = iv_cx + iv_w / 2
    out_left = out_cx - out_w / 2

    p1_a, p1_b = (iv_right, iv_cy + 0.22), (out_left, y_top)
    p2_a, p2_b = (iv_right, iv_cy),        (out_left, y_mid)
    p3_a, p3_b = (iv_right, iv_cy - 0.22), (out_left, y_bot)

    add_arrow(ax, *p1_a, *p1_b)
    add_arrow(ax, *p2_a, *p2_b)
    add_arrow(ax, *p3_a, *p3_b)

    # ----- Moderation arrows: L-shaped routing on the right rail -----
    # The dashed line leaves the moderator's right edge, runs a short
    # distance horizontally, then drops down the right rail, then turns
    # LEFT to meet each path at a clean landing point on the OUTCOME side
    # of the diagram. This routes the moderation signal AROUND the
    # outcome boxes instead of through them.
    mod_right = (mod_cx + mod_w / 2, mod_cy)

    # First, a single dashed segment from the moderator out to the rail.
    rail_top = mod_cy
    ax.plot([mod_right[0], rail_x], [rail_top, rail_top],
            color=BORDER, linewidth=ARROW_LW,
            linestyle=(0, (3, 2)), solid_capstyle="butt", zorder=1)

    # Drop the rail down to where it serves both P1 and P2 landings.
    p1_land = (out_cx + out_w / 2 + 0.05, y_top)         # right edge of Y1
    p2_land = (out_cx + out_w / 2 + 0.05, y_mid)         # right edge of Y2

    # Vertical rail from rail_top down to p1 landing
    ax.plot([rail_x, rail_x], [rail_top, y_top],
            color=BORDER, linewidth=ARROW_LW,
            linestyle=(0, (3, 2)), solid_capstyle="butt", zorder=1)
    # Continue rail down to p2 landing
    ax.plot([rail_x, rail_x], [y_top, y_mid],
            color=BORDER, linewidth=ARROW_LW,
            linestyle=(0, (3, 2)), solid_capstyle="butt", zorder=1)

    # Two short horizontal arrows from the rail back to the right edge
    # of the outcome boxes — these are the moderation "landings" and
    # carry the dashed-arrow heads, indicating that DCR moderates the
    # X --> Y1 and X --> Y2 effects.
    add_arrow(ax, rail_x, y_top, p1_land[0], p1_land[1], dashed=True)
    add_arrow(ax, rail_x, y_mid, p2_land[0], p2_land[1], dashed=True)

    # ----- Moderator label on the rail -----
    label_with_halo(ax, rail_x, (y_top + y_mid) / 2, "moderates",
                    italic=True, weight="normal", fontsize=9.5,
                    padx=0.20)

    # ----- Proposition labels on the causal arrows (with white halo) -----
    def midpoint(x1, y1, x2, y2, t=0.5):
        return x1 + t * (x2 - x1), y1 + t * (y2 - y1)

    p1_lbl = midpoint(*p1_a, *p1_b, t=0.32)
    p2_lbl = midpoint(*p2_a, *p2_b, t=0.32)
    p3_lbl = midpoint(*p3_a, *p3_b, t=0.32)
    label_with_halo(ax, p1_lbl[0], p1_lbl[1] + 0.04, "P1")
    label_with_halo(ax, p2_lbl[0], p2_lbl[1] + 0.20, "P2")
    label_with_halo(ax, p3_lbl[0], p3_lbl[1] - 0.04, "P3")

    # ----- Bottom legend strip -----
    legend_y = 0.20
    ax.plot([0.70, 1.45], [legend_y, legend_y], color=BORDER,
            linewidth=ARROW_LW, solid_capstyle="butt")
    ax.annotate("", xy=(1.55, legend_y), xytext=(1.45, legend_y),
                arrowprops=dict(arrowstyle="-|>", color=BORDER, lw=ARROW_LW))
    ax.text(1.65, legend_y, "direct effect (proposition)",
            ha="left", va="center", fontsize=9.5)

    ax.plot([4.85, 5.60], [legend_y, legend_y], color=BORDER,
            linewidth=ARROW_LW, linestyle=(0, (3, 2)), solid_capstyle="butt")
    ax.annotate("", xy=(5.70, legend_y), xytext=(5.60, legend_y),
                arrowprops=dict(arrowstyle="-|>", color=BORDER, lw=ARROW_LW))
    ax.text(5.80, legend_y, "moderating effect",
            ha="left", va="center", fontsize=9.5)

    plt.subplots_adjust(left=0.0, right=1.0, top=1.0, bottom=0.0)
    plt.savefig(OUT, dpi=400, bbox_inches="tight", facecolor="white")
    print(f"Saved {OUT}")


if __name__ == "__main__":
    main()
