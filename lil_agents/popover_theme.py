"""
popover_theme.py — Visual theme definitions for the chat popover.

Port of PopoverTheme.swift. Each theme is a named dataclass holding all
colors (as (r,g,b,a) tuples) and style constants used by ChatPopover and
BubbleWindow. GTK CSS is generated on demand from these values.

Four themes:
  peach   — warm, playful, light background (default)
  midnight — dark, orange-accented, terminal aesthetic
  cloud   — light gray, blue-accented, clean
  moss    — muted green, earthy, retro

Usage:
    from lil_agents.popover_theme import get_theme
    t = get_theme("peach")
    t.popover_bg   # (r, g, b, a) tuple
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Tuple

RGBA = Tuple[float, float, float, float]


@dataclass(frozen=True)
class PopoverTheme:
    name: str

    # Popover window
    popover_bg:           RGBA
    popover_border:       RGBA
    border_width:         float
    corner_radius:        float

    # Title bar
    title_bg:             RGBA
    title_text:           RGBA
    title_format:         str   # "upper" | "lower" | "cap"

    # Separator line between title bar and content
    separator:            RGBA

    # Terminal / chat area
    text_primary:         RGBA
    text_dim:             RGBA
    accent:               RGBA
    error:                RGBA
    success:              RGBA
    input_bg:             RGBA

    # Speech bubbles
    bubble_bg:            RGBA
    bubble_border:        RGBA
    bubble_text:          RGBA
    bubble_done_border:   RGBA
    bubble_done_text:     RGBA

    def format_provider(self, name: str) -> str:
        """Format provider name per theme style."""
        if self.title_format == "upper":
            return name.upper()
        if self.title_format == "lower":
            return name.lower()
        return name.capitalize()

    def css_color(self, rgba: RGBA) -> str:
        r, g, b, a = rgba
        return f"rgba({int(r*255)},{int(g*255)},{int(b*255)},{a:.2f})"


# ---------------------------------------------------------------------------
# Theme presets (exact values from PopoverTheme.swift)
# ---------------------------------------------------------------------------

PEACH = PopoverTheme(
    name="peach",
    popover_bg         = (1.00, 0.97, 0.92, 0.97),
    popover_border     = (0.95, 0.55, 0.65, 0.80),
    border_width       = 2.5,
    corner_radius      = 24,
    title_bg           = (0.98, 0.93, 0.88, 1.00),
    title_text         = (0.85, 0.35, 0.45, 1.00),
    title_format       = "lower",
    separator          = (0.95, 0.55, 0.65, 0.25),
    text_primary       = (0.20, 0.18, 0.22, 1.00),
    text_dim           = (0.50, 0.47, 0.52, 1.00),
    accent             = (0.85, 0.35, 0.45, 1.00),
    error              = (0.90, 0.30, 0.20, 1.00),
    success            = (0.30, 0.72, 0.50, 1.00),
    input_bg           = (1.00, 0.98, 0.95, 1.00),
    bubble_bg          = (1.00, 0.95, 0.90, 0.95),
    bubble_border      = (0.95, 0.55, 0.65, 0.60),
    bubble_text        = (0.55, 0.50, 0.52, 1.00),
    bubble_done_border = (0.30, 0.75, 0.50, 0.70),
    bubble_done_text   = (0.20, 0.60, 0.40, 1.00),
)

MIDNIGHT = PopoverTheme(
    name="midnight",
    popover_bg         = (0.07, 0.07, 0.07, 0.96),
    popover_border     = (1.00, 0.40, 0.00, 0.70),
    border_width       = 1.5,
    corner_radius      = 12,
    title_bg           = (0.10, 0.10, 0.10, 1.00),
    title_text         = (1.00, 0.40, 0.00, 1.00),
    title_format       = "upper",
    separator          = (1.00, 0.40, 0.00, 0.30),
    text_primary       = (1.00, 1.00, 1.00, 1.00),
    text_dim           = (0.60, 0.60, 0.60, 1.00),
    accent             = (1.00, 0.40, 0.00, 1.00),
    error              = (1.00, 0.30, 0.20, 1.00),
    success            = (0.40, 0.65, 0.40, 1.00),
    input_bg           = (0.12, 0.12, 0.12, 1.00),
    bubble_bg          = (0.10, 0.10, 0.10, 0.92),
    bubble_border      = (1.00, 0.40, 0.00, 0.60),
    bubble_text        = (0.70, 0.70, 0.70, 1.00),
    bubble_done_border = (0.30, 0.80, 0.30, 0.70),
    bubble_done_text   = (0.30, 0.85, 0.30, 1.00),
)

CLOUD = PopoverTheme(
    name="cloud",
    popover_bg         = (0.94, 0.95, 0.96, 0.98),
    popover_border     = (0.78, 0.80, 0.84, 0.60),
    border_width       = 1.0,
    corner_radius      = 16,
    title_bg           = (0.88, 0.90, 0.93, 1.00),
    title_text         = (0.30, 0.30, 0.35, 1.00),
    title_format       = "lower",
    separator          = (0.80, 0.82, 0.85, 0.40),
    text_primary       = (0.15, 0.15, 0.20, 1.00),
    text_dim           = (0.50, 0.50, 0.55, 1.00),
    accent             = (0.00, 0.47, 0.84, 1.00),
    error              = (0.85, 0.20, 0.15, 1.00),
    success            = (0.20, 0.65, 0.30, 1.00),
    input_bg           = (1.00, 1.00, 1.00, 1.00),
    bubble_bg          = (0.94, 0.95, 0.97, 0.95),
    bubble_border      = (0.00, 0.47, 0.84, 0.40),
    bubble_text        = (0.45, 0.47, 0.52, 1.00),
    bubble_done_border = (0.20, 0.70, 0.30, 0.60),
    bubble_done_text   = (0.15, 0.55, 0.20, 1.00),
)

MOSS = PopoverTheme(
    name="moss",
    popover_bg         = (0.82, 0.84, 0.78, 0.98),
    popover_border     = (0.55, 0.58, 0.50, 0.80),
    border_width       = 2.0,
    corner_radius      = 10,
    title_bg           = (0.72, 0.75, 0.68, 1.00),
    title_text         = (0.15, 0.17, 0.12, 1.00),
    title_format       = "cap",
    separator          = (0.55, 0.58, 0.50, 0.50),
    text_primary       = (0.10, 0.12, 0.08, 1.00),
    text_dim           = (0.35, 0.38, 0.30, 1.00),
    accent             = (0.20, 0.22, 0.15, 1.00),
    error              = (0.60, 0.15, 0.10, 1.00),
    success            = (0.15, 0.40, 0.15, 1.00),
    input_bg           = (0.88, 0.90, 0.84, 1.00),
    bubble_bg          = (0.82, 0.84, 0.78, 0.95),
    bubble_border      = (0.55, 0.58, 0.50, 0.70),
    bubble_text        = (0.40, 0.42, 0.38, 1.00),
    bubble_done_border = (0.20, 0.50, 0.20, 0.70),
    bubble_done_text   = (0.15, 0.40, 0.15, 1.00),
)

_THEMES = {t.name: t for t in (PEACH, MIDNIGHT, CLOUD, MOSS)}


def get_theme(name: str) -> PopoverTheme:
    """Return theme by name string; defaults to PEACH."""
    return _THEMES.get(name, PEACH)


def theme_with_character_color(
    theme: PopoverTheme, char_color: RGBA
) -> PopoverTheme:
    """
    In Peach theme only, tint popover border/title/accent toward the
    character's color (matching PopoverTheme.withCharacterColor in Swift).
    """
    if theme.name != "peach":
        return theme
    r, g, b, _ = char_color
    tinted_border   = (r, g, b, 0.60)
    tinted_accent   = (r, g, b, 1.00)
    tinted_title_bg = (min(r * 0.3 + 0.7, 1), min(g * 0.3 + 0.7, 1), min(b * 0.3 + 0.7, 1), 1.0)
    tinted_sep      = (min(r + 0.4, 1), min(g + 0.4, 1), min(b + 0.4, 1), 0.25)
    bubble_bg_r     = (min(r * 0.15 + 0.85, 1), min(g * 0.15 + 0.85, 1), min(b * 0.15 + 0.85, 1), 0.95)
    return PopoverTheme(
        name           = theme.name,
        popover_bg     = theme.popover_bg,
        popover_border = tinted_border,
        border_width   = theme.border_width,
        corner_radius  = theme.corner_radius,
        title_bg       = tinted_title_bg,
        title_text     = tinted_accent,
        title_format   = theme.title_format,
        separator      = tinted_sep,
        text_primary   = theme.text_primary,
        text_dim       = theme.text_dim,
        accent         = tinted_accent,
        error          = theme.error,
        success        = theme.success,
        input_bg       = theme.input_bg,
        bubble_bg      = bubble_bg_r,
        bubble_border  = tinted_border,
        bubble_text    = theme.bubble_text,
        bubble_done_border = theme.bubble_done_border,
        bubble_done_text   = theme.bubble_done_text,
    )
