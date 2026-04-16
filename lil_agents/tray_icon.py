"""
tray_icon.py — System tray icon + menu for lil-agents.

Uses AyatanaAppIndicator3 (libayatana-appindicator3-1), which is the
standard tray indicator library on Ubuntu 22.04 GNOME with AppIndicator
support (ubuntu-appindicator GNOME extension, usually pre-installed).

Fallback: if AyatanaAppIndicator3 is not available, falls back to
          Gtk.StatusIcon (deprecated but available everywhere).

Menu structure (TRAY-01–07):
  ✓ Ali visible     [toggle]
  ✓ Adi visible     [toggle]
  ──────────────────
  Provider >
      • Claude       [radio]
      • Gemini       [radio, greyed if unavailable]
  ──────────────────
  Size >
      • Large
      • Medium
      • Small
  ──────────────────
  Style >
      • Peach
      • Midnight
      • Cloud
      • Moss
  ──────────────────
  ✓ Sounds enabled  [toggle]
  ──────────────────
  Quit

Requirements: TRAY-01, TRAY-02, TRAY-03, TRAY-04, TRAY-05, TRAY-06, TRAY-07
"""
from __future__ import annotations

from typing import Optional, TYPE_CHECKING

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib

if TYPE_CHECKING:
    from .app import LilAgentsApp

# Try AyatanaAppIndicator3 first; fall back to Gtk.StatusIcon
_USE_INDICATOR = False
try:
    gi.require_version("AyatanaAppIndicator3", "0.1")
    from gi.repository import AyatanaAppIndicator3 as AppIndicator3
    _USE_INDICATOR = True
except (ValueError, ImportError):
    try:
        gi.require_version("AppIndicator3", "0.1")
        from gi.repository import AppIndicator3
        _USE_INDICATOR = True
    except (ValueError, ImportError):
        AppIndicator3 = None

# Built-in icon name (from icon theme) or a simple text label
_INDICATOR_ID   = "lil-agents"
_INDICATOR_ICON = "computer-symbolic"   # fallback system icon

PROVIDERS = ["claude", "gemini"]
SIZES     = [("Large", "large"), ("Medium", "medium"), ("Small", "small")]
STYLES    = [
    ("Peach",    "peach"),
    ("Midnight", "midnight"),
    ("Cloud",    "cloud"),
    ("Moss",     "moss"),
]


class TrayIcon:
    """
    Creates and manages the system tray indicator and its menu.

    Parameters
    ----------
    app:       LilAgentsApp instance — all menu actions call methods on it.
    providers: {'claude': True, 'gemini': False} availability map.
    config:    Current AppConfig (for setting initial check states).
    """

    def __init__(self, app: "LilAgentsApp", providers: dict, config) -> None:
        self._app       = app
        self._providers = providers
        self._config    = config
        self._menu      = self._build_menu()

        if _USE_INDICATOR and AppIndicator3 is not None:
            self._indicator = AppIndicator3.Indicator.new(
                _INDICATOR_ID,
                _INDICATOR_ICON,
                AppIndicator3.IndicatorCategory.APPLICATION_STATUS,
            )
            self._indicator.set_status(AppIndicator3.IndicatorStatus.ACTIVE)
            self._indicator.set_menu(self._menu)
        else:
            # Fallback: Gtk.StatusIcon
            print("[tray_icon] AyatanaAppIndicator3 not found; using Gtk.StatusIcon fallback.")
            self._status_icon = Gtk.StatusIcon.new_from_icon_name(_INDICATOR_ICON)
            self._status_icon.set_tooltip_text("lil-agents")
            self._status_icon.set_visible(True)
            self._status_icon.connect("popup-menu", self._on_status_icon_popup)
            self._status_icon.connect("activate",   self._on_status_icon_popup)

    # ------------------------------------------------------------------
    # Menu construction
    # ------------------------------------------------------------------

    def _build_menu(self) -> Gtk.Menu:
        menu = Gtk.Menu()

        # ---- Character toggles (TRAY-02) ----
        self._ali_item = Gtk.CheckMenuItem(label="Ali visible")
        self._ali_item.set_active(self._config.ali_visible)
        self._ali_item.connect("toggled", self._on_ali_toggled)
        menu.append(self._ali_item)

        self._adi_item = Gtk.CheckMenuItem(label="Adi visible")
        self._adi_item.set_active(self._config.adi_visible)
        self._adi_item.connect("toggled", self._on_adi_toggled)
        menu.append(self._adi_item)

        menu.append(Gtk.SeparatorMenuItem())

        # ---- Provider submenu (TRAY-03) ----
        prov_item = Gtk.MenuItem(label="Provider")
        prov_sub  = Gtk.Menu()
        prov_group = []
        for pname in PROVIDERS:
            avail = self._providers.get(pname, False)
            label = pname.capitalize() + ("" if avail else " (not installed)")
            item  = Gtk.RadioMenuItem.new_with_label(prov_group, label)
            prov_group = item.get_group()
            item.set_active(self._config.default_provider == pname)
            item.set_sensitive(avail)
            item.connect("toggled", self._on_provider_toggled, pname)
            prov_sub.append(item)
        prov_item.set_submenu(prov_sub)
        menu.append(prov_item)

        menu.append(Gtk.SeparatorMenuItem())

        # ---- Size submenu (TRAY-04) ----
        size_item = Gtk.MenuItem(label="Size")
        size_sub  = Gtk.Menu()
        size_group = []
        for label, key in SIZES:
            item = Gtk.RadioMenuItem.new_with_label(size_group, label)
            size_group = item.get_group()
            item.set_active(self._config.character_size == key)
            item.connect("toggled", self._on_size_toggled, key)
            size_sub.append(item)
        size_item.set_submenu(size_sub)
        menu.append(size_item)

        menu.append(Gtk.SeparatorMenuItem())

        # ---- Style submenu (TRAY-05) ----
        style_item = Gtk.MenuItem(label="Style")
        style_sub  = Gtk.Menu()
        style_group = []
        for label, key in STYLES:
            item = Gtk.RadioMenuItem.new_with_label(style_group, label)
            style_group = item.get_group()
            item.set_active(self._config.theme == key)
            item.connect("toggled", self._on_style_toggled, key)
            style_sub.append(item)
        style_item.set_submenu(style_sub)
        menu.append(style_item)

        menu.append(Gtk.SeparatorMenuItem())

        # ---- Sounds toggle (TRAY-06) ----
        self._sounds_item = Gtk.CheckMenuItem(label="Sounds enabled")
        self._sounds_item.set_active(self._config.sounds_enabled)
        self._sounds_item.connect("toggled", self._on_sounds_toggled)
        menu.append(self._sounds_item)

        menu.append(Gtk.SeparatorMenuItem())

        # ---- Quit (TRAY-07) ----
        quit_item = Gtk.MenuItem(label="Quit")
        quit_item.connect("activate", self._on_quit)
        menu.append(quit_item)

        menu.show_all()
        return menu

    # ------------------------------------------------------------------
    # Menu callbacks
    # ------------------------------------------------------------------

    def _on_ali_toggled(self, item: Gtk.CheckMenuItem) -> None:
        self._app.set_character_visible("ali", item.get_active())

    def _on_adi_toggled(self, item: Gtk.CheckMenuItem) -> None:
        self._app.set_character_visible("adi", item.get_active())

    def _on_provider_toggled(self, item: Gtk.RadioMenuItem, pname: str) -> None:
        if item.get_active():
            self._app._on_provider_changed(pname)

    def _on_size_toggled(self, item: Gtk.RadioMenuItem, key: str) -> None:
        if item.get_active():
            self._app.set_character_size(key)

    def _on_style_toggled(self, item: Gtk.RadioMenuItem, key: str) -> None:
        if item.get_active():
            self._app.set_theme(key)

    def _on_sounds_toggled(self, item: Gtk.CheckMenuItem) -> None:
        self._app.set_sounds_enabled(item.get_active())

    def _on_quit(self, item) -> None:
        self._app.quit_app()

    # ------------------------------------------------------------------
    # Gtk.StatusIcon fallback popup
    # ------------------------------------------------------------------

    def _on_status_icon_popup(self, icon, button=0, time=0) -> None:
        self._menu.popup(None, None, None, None, button, time)
