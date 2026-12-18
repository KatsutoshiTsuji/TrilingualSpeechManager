# globalPlugins/tsm/__init__.py
# GlobalPlugin for Trilingual Speech Manager (TSM):
# Adds dedicated items to NVDA's Preferences and Help menus and provides quick gestures.

from __future__ import annotations

import os
from typing import Optional
import webbrowser

import globalPluginHandler
import globalVars
import gui
from logHandler import log
from scriptHandler import script
import ui
import wx

from synthDrivers._tsmCore.config_spec import (
    ensure_config_spec,
    get_config,
    get_enabled_languages,
    get_str,
)
from synthDrivers._tsmCore.i18n import is_japanese_ui, translate as _
from synthDrivers._tsmCore.languages import (
    LATIN_LANGUAGE_CODES,
    get_language_display_name,
)
from .settings_panel import open_tsm_settings_dialog


def _resolve_help_doc_path() -> Optional[str]:
    addon_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    preferred_langs = ("ja", "en") if is_japanese_ui() else ("en", "ja")
    for lang_dir in preferred_langs:
        candidate = os.path.join(addon_root, "doc", lang_dir, "readme.html")
        if os.path.isfile(candidate):
            return candidate
    return None


def _open_help_doc() -> None:
    help_path = _resolve_help_doc_path()
    if not help_path:
        ui.message(_("Could not open Trilingual Speech Manager help file."))
        return
    try:
        os.startfile(help_path)
    except Exception:
        try:
            webbrowser.open(f"file:///{help_path.replace(os.sep, '/')}")
        except Exception:
            log.error(f"TSM: Failed to open help file '{help_path}'", exc_info=True)
            ui.message(_("Could not open Trilingual Speech Manager help file."))


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
    scriptCategory = _("Trilingual Speech Manager")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        ensure_config_spec()
        self._prefs_menu_item = None
        self._help_menu_item = None
        if globalVars.appArgs.secure:
            return
        wx.CallAfter(self._install_menu_items)

    def _install_menu_items(self) -> None:
        try:
            tray = getattr(gui.mainFrame, "sysTrayIcon", None)
            if tray is None:
                return

            prefs_menu = getattr(tray, "preferencesMenu", None)
            if prefs_menu is not None and self._prefs_menu_item is None:
                self._prefs_menu_item = prefs_menu.Append(
                    wx.ID_ANY,
                    _("Trilingual Speech Manager..."),
                    _("Opens Trilingual Speech Manager settings."),
                )
                tray.Bind(wx.EVT_MENU, self._on_open_settings_menu, self._prefs_menu_item)

            help_menu = getattr(tray, "helpMenu", None)
            if help_menu is not None and self._help_menu_item is None:
                self._help_menu_item = help_menu.Append(
                    wx.ID_ANY,
                    _("Trilingual Speech Manager Help"),
                    _("Opens Trilingual Speech Manager help documentation."),
                )
                tray.Bind(wx.EVT_MENU, self._on_open_help_menu, self._help_menu_item)
        except Exception:
            log.error("TSM: Failed to register NVDA menu items", exc_info=True)

    def _remove_menu_items(self) -> None:
        try:
            tray = getattr(gui.mainFrame, "sysTrayIcon", None)
            if tray is None:
                return

            prefs_menu = getattr(tray, "preferencesMenu", None)
            if prefs_menu is not None and self._prefs_menu_item is not None:
                try:
                    prefs_menu.Remove(self._prefs_menu_item)
                except Exception:
                    pass
                self._prefs_menu_item = None

            help_menu = getattr(tray, "helpMenu", None)
            if help_menu is not None and self._help_menu_item is not None:
                try:
                    help_menu.Remove(self._help_menu_item)
                except Exception:
                    pass
                self._help_menu_item = None
        except Exception:
            log.debug("TSM: Ignored error while removing menu items", exc_info=True)

    def _on_open_settings_menu(self, evt) -> None:
        if globalVars.appArgs.secure:
            return
        open_tsm_settings_dialog(gui.mainFrame)

    def _on_open_help_menu(self, evt) -> None:
        if globalVars.appArgs.secure:
            return
        _open_help_doc()

    def terminate(self):
        self._remove_menu_items()
        super().terminate()

    @script(
        description=_(
            "Cycles the Latin language detection mode across enabled Latin languages."
        )
    )
    def script_cycleDetectionMode(self, gesture):
        enabled_latin = [
            code for code in get_enabled_languages() if code in LATIN_LANGUAGE_CODES
        ]
        if not enabled_latin:
            ui.message(_("No Latin languages are currently enabled."))
            return

        modes = ["auto"] + enabled_latin
        current = get_str("detectionMode", "auto")
        try:
            next_idx = (modes.index(current) + 1) % len(modes)
        except ValueError:
            next_idx = 0
        next_mode = modes[next_idx]

        conf = get_config()
        conf["detectionMode"] = next_mode
        if next_mode == "auto":
            ui.message(_("TSM detection mode: Auto"))
        else:
            name = get_language_display_name(next_mode, is_japanese_ui())
            ui.message(_("TSM detection mode: Force {name}").format(name=name))

    @script(description=_("Opens Trilingual Speech Manager settings."))
    def script_openSettings(self, gesture):
        if globalVars.appArgs.secure:
            return
        wx.CallAfter(open_tsm_settings_dialog, gui.mainFrame)

    @script(description=_("Opens Trilingual Speech Manager help documentation."))
    def script_openHelp(self, gesture):
        if globalVars.appArgs.secure:
            return
        wx.CallAfter(_open_help_doc)
