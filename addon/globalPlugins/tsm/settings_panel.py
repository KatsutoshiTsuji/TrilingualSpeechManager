# globalPlugins/tsm/settings_panel.py
# Multi-category settings dialog for Trilingual Speech Manager (TSM).
# Mirrors NVDA's standard Settings dialog UX (left category list + right panel),
# supporting 1 primary language and up to 9 dynamically added languages (max 10).

from __future__ import annotations

import threading
from typing import Optional

import gui
from gui import guiHelper
from logHandler import log
from speech.commands import LangChangeCommand
import synthDriverHandler
import ui
import wx

from synthDrivers._tsmCore.config_spec import (
    ensure_config_spec,
    get_bool,
    get_config,
    get_enabled_languages,
    get_int,
    get_primary_language,
    get_str,
    locale_for_lang,
    resolve_default_synth,
    save_enabled_languages,
)
from synthDrivers._tsmCore.i18n import is_japanese_ui, translate as _
from synthDrivers._tsmCore.languages import (
    ALL_LANGUAGE_CODES,
    LATIN_LANGUAGE_CODES,
    MAX_ENABLED_LANGUAGES,
    get_language_display_name,
    get_language_spec,
    get_locale_choices,
)


_STRATEGY_CHOICES = (
    ("sentence", "Sentence (recommended)"),
    ("word", "Word"),
)

_active_dialog: Optional["TSMSettingsDialog"] = None


def _query_voices_for_synth(synth_name: str) -> list[tuple[str, str]]:
    """
    Safely retrieve [(voice_id, display_name), ...] for a given synthesizer name.
    Reuses an active or pooled instance when possible to avoid driver contention.
    """
    if not synth_name or synth_name in ("tsm", "TSM", "silence"):
        return []

    def _extract_voices(instance) -> list[tuple[str, str]]:
        voices_dict = getattr(instance, "availableVoices", None)
        if not voices_dict:
            return []
        result = []
        for voice_id, voice_info in voices_dict.items():
            display = getattr(voice_info, "displayName", None) or str(voice_id)
            result.append((str(voice_id), str(display)))
        return result

    cur = synthDriverHandler.getSynth()
    if cur is not None:
        if cur.name == synth_name:
            try:
                return _extract_voices(cur)
            except Exception:
                log.debug(
                    f"TSM: Failed reading voices from active synth '{synth_name}'",
                    exc_info=True,
                )
        elif cur.name == "tsm" and hasattr(cur, "get_pooled_synth"):
            pooled = cur.get_pooled_synth(synth_name)
            if pooled is not None:
                try:
                    return _extract_voices(pooled)
                except Exception:
                    log.debug(
                        f"TSM: Failed reading voices from pooled synth '{synth_name}'",
                        exc_info=True,
                    )

    temp = None
    try:
        driver_cls = synthDriverHandler._getSynthDriver(synth_name)
        temp = driver_cls()
        return _extract_voices(temp)
    except Exception:
        log.debug(f"TSM: Could not inspect voices for synth '{synth_name}'", exc_info=True)
        return []
    finally:
        if temp is not None:
            try:
                temp.terminate()
            except Exception:
                pass


def _select_by_value(ctrl: wx.Choice, pairs, value: str) -> None:
    for idx, (val, _label) in enumerate(pairs):
        if val == value:
            ctrl.SetSelection(idx)
            return
    if ctrl.GetCount() > 0:
        ctrl.SetSelection(0)


def _preview_language_voice(
    *,
    lang: str,
    synth_name: str,
    voice: str,
    locale_tag: str,
    rate: int,
    rate_boost: bool,
    volume: int,
) -> None:
    """Speak a short sample sentence using the panel's current (possibly unsaved) values."""
    spec = get_language_spec(lang)
    sample_text = spec.sample_text if spec else "Test."

    cur = synthDriverHandler.getSynth()
    if (
        cur is not None
        and cur.name == "tsm"
        and hasattr(cur, "speak_test_sample")
        and cur.speak_test_sample(
            lang=lang,
            synth_name=synth_name,
            voice=voice,
            rate=rate,
            rate_boost=rate_boost,
            volume=volume,
            locale_tag=locale_tag,
            text=sample_text,
        )
    ):
        return

    available = [
        name
        for name, _desc in synthDriverHandler.getSynthList()
        if name not in ("tsm", "TSM", "silence")
    ]
    resolved = (
        synth_name
        if (synth_name and synth_name in available)
        else resolve_default_synth(lang, available)
    )
    if not resolved or resolved == "silence":
        return

    def _run_temp_preview() -> None:
        done_evt = threading.Event()
        temp = None

        def _on_done(synth=None):
            if synth is temp:
                done_evt.set()

        synthDriverHandler.synthDoneSpeaking.register(_on_done)
        try:
            driver_cls = synthDriverHandler._getSynthDriver(resolved)
            temp = driver_cls()
            temp.initSettings()
            seq = [sample_text]
            if voice:
                try:
                    temp.voice = voice
                except Exception:
                    pass
            elif LangChangeCommand in getattr(temp, "supportedCommands", ()):
                seq.insert(0, LangChangeCommand(locale_tag))

            settings = getattr(temp, "supportedSettings", ())
            setting_ids = {getattr(s, "id", None) for s in settings}
            if "rateBoost" in setting_ids:
                try:
                    temp.rateBoost = bool(rate_boost)
                except Exception:
                    pass
            if "rate" in setting_ids or hasattr(temp, "rate"):
                try:
                    temp.rate = int(rate)
                except Exception:
                    pass
            if "volume" in setting_ids or hasattr(temp, "volume"):
                try:
                    temp.volume = int(volume)
                except Exception:
                    pass

            temp.speak(seq)
            done_evt.wait(timeout=6.0)
        except Exception as err:
            log.warning(f"TSM: Failed to preview voice on '{resolved}': {err}", exc_info=True)
            wx.CallAfter(ui.message, _("Failed to test voice: {error}").format(error=err))
        finally:
            synthDriverHandler.synthDoneSpeaking.unregister(_on_done)
            if temp is not None:
                try:
                    temp.terminate()
                except Exception:
                    pass

    threading.Thread(target=_run_temp_preview, name="TSM.VoicePreview", daemon=True).start()


class _GeneralSettingsPage(wx.Panel):
    """General TSM settings and dynamic language management (up to 10 languages)."""

    def __init__(self, parent: wx.Window, dialog: "TSMSettingsDialog") -> None:
        super().__init__(parent)
        self._dialog = dialog
        self._ja_ui = is_japanese_ui()

        main_sizer = wx.BoxSizer(wx.VERTICAL)
        helper = guiHelper.BoxSizerHelper(self, sizer=main_sizer)

        # --- Primary language selector ---
        self._primary_choices: list[tuple[str, str]] = [
            (code, get_language_display_name(code, self._ja_ui))
            for code in ALL_LANGUAGE_CODES
        ]
        self._primary_ctrl = helper.addLabeledControl(
            _("&Primary language:"),
            wx.Choice,
            choices=[label for _code, label in self._primary_choices],
        )
        _select_by_value(self._primary_ctrl, self._primary_choices, dialog.primary_lang)
        self._primary_ctrl.Bind(wx.EVT_CHOICE, self._on_primary_changed)

        # --- Add additional language (up to MAX_ENABLED_LANGUAGES) ---
        self._add_choices: list[tuple[str, str]] = []
        self._add_lang_ctrl = helper.addLabeledControl(
            _("Add &language:"),
            wx.Choice,
            choices=[],
        )
        self._add_btn = helper.addItem(wx.Button(self, label=_("Add la&nguage")))
        self._add_btn.Bind(wx.EVT_BUTTON, self._on_add_clicked)

        # --- Detection & language switching options ---
        self._strategy_ctrl = helper.addLabeledControl(
            _("Script / Latin switching strategy:"),
            wx.Choice,
            choices=[_(label) for _val, label in _STRATEGY_CHOICES],
        )
        _select_by_value(
            self._strategy_ctrl, _STRATEGY_CHOICES, get_str("strategy", "sentence")
        )

        self._mode_choices: list[tuple[str, str]] = []
        self._mode_ctrl = helper.addLabeledControl(
            _("Latin language detection mode:"),
            wx.Choice,
            choices=[],
        )

        self._default_latin_choices: list[tuple[str, str]] = []
        self._default_latin_ctrl = helper.addLabeledControl(
            _("Fallback Latin language for short or ambiguous text:"),
            wx.Choice,
            choices=[],
        )

        self._respect_markup_cb = helper.addItem(
            wx.CheckBox(
                self,
                label=_("Respect explicit markup language tags (e.g. HTML lang attribute)"),
            )
        )
        self._respect_markup_cb.SetValue(get_bool("respectMarkupLang", True))

        self._context_cb = helper.addItem(
            wx.CheckBox(
                self,
                label=_("Keep previous language context within the same utterance"),
            )
        )
        self._context_cb.SetValue(get_bool("contextCarryOver", True))

        self.refresh_dynamic_controls(
            initial_mode=get_str("detectionMode", "auto"),
            initial_default_latin=get_str("defaultLatinLanguage", "en"),
        )

        self.SetSizer(main_sizer)

    def refresh_dynamic_controls(
        self,
        *,
        initial_mode: Optional[str] = None,
        initial_default_latin: Optional[str] = None,
    ) -> None:
        enabled = self._dialog.enabled_langs
        _select_by_value(self._primary_ctrl, self._primary_choices, self._dialog.primary_lang)

        # Refresh "Add language" dropdown with remaining catalog languages.
        remaining = [
            (code, get_language_display_name(code, self._ja_ui))
            for code in ALL_LANGUAGE_CODES
            if code not in enabled
        ]
        self._add_choices = remaining
        self._add_lang_ctrl.Clear()
        for _code, label in remaining:
            self._add_lang_ctrl.Append(label)
        can_add = bool(remaining) and len(enabled) < MAX_ENABLED_LANGUAGES
        if remaining:
            self._add_lang_ctrl.SetSelection(0)
        self._add_lang_ctrl.Enable(can_add)
        self._add_btn.Enable(can_add)

        # Refresh Latin detection mode and fallback Latin language choices.
        enabled_latin = [c for c in enabled if c in LATIN_LANGUAGE_CODES]

        cur_mode = (
            initial_mode
            if initial_mode is not None
            else self.get_detection_mode()
        )
        mode_choices: list[tuple[str, str]] = [("auto", _("Auto detect"))]
        for code in enabled_latin:
            name = get_language_display_name(code, self._ja_ui)
            mode_choices.append((code, _("Force {name}").format(name=name)))
        self._mode_choices = mode_choices
        self._mode_ctrl.Clear()
        for _val, label in mode_choices:
            self._mode_ctrl.Append(label)
        _select_by_value(self._mode_ctrl, mode_choices, cur_mode)
        self._mode_ctrl.Enable(len(enabled_latin) >= 1)

        cur_default = (
            initial_default_latin
            if initial_default_latin is not None
            else self.get_default_latin()
        )
        latin_choices = [
            (code, get_language_display_name(code, self._ja_ui))
            for code in (enabled_latin or ["en"])
        ]
        self._default_latin_choices = latin_choices
        self._default_latin_ctrl.Clear()
        for _val, label in latin_choices:
            self._default_latin_ctrl.Append(label)
        _select_by_value(self._default_latin_ctrl, latin_choices, cur_default)
        self._default_latin_ctrl.Enable(len(enabled_latin) >= 1)

    def _on_primary_changed(self, evt) -> None:
        idx = self._primary_ctrl.GetSelection()
        if 0 <= idx < len(self._primary_choices):
            new_primary = self._primary_choices[idx][0]
            self._dialog.change_primary_language(new_primary)

    def _on_add_clicked(self, evt) -> None:
        if len(self._dialog.enabled_langs) >= MAX_ENABLED_LANGUAGES:
            ui.message(
                _("Maximum of {max} languages reached.").format(max=MAX_ENABLED_LANGUAGES)
            )
            return
        idx = self._add_lang_ctrl.GetSelection()
        if not (0 <= idx < len(self._add_choices)):
            ui.message(_("No additional languages available to add."))
            return
        lang_code = self._add_choices[idx][0]
        self._dialog.add_language(lang_code)

    def get_strategy(self) -> str:
        idx = self._strategy_ctrl.GetSelection()
        if 0 <= idx < len(_STRATEGY_CHOICES):
            return _STRATEGY_CHOICES[idx][0]
        return "sentence"

    def get_detection_mode(self) -> str:
        idx = self._mode_ctrl.GetSelection()
        if 0 <= idx < len(self._mode_choices):
            return self._mode_choices[idx][0]
        return "auto"

    def get_default_latin(self) -> str:
        idx = self._default_latin_ctrl.GetSelection()
        if 0 <= idx < len(self._default_latin_choices):
            return self._default_latin_choices[idx][0]
        return "en"

    def save_to_config(self, conf) -> None:
        conf["strategy"] = self.get_strategy()
        conf["detectionMode"] = self.get_detection_mode()
        conf["defaultLatinLanguage"] = self.get_default_latin()
        conf["respectMarkupLang"] = bool(self._respect_markup_cb.GetValue())
        conf["contextCarryOver"] = bool(self._context_cb.GetValue())


class _LanguageSettingsPage(wx.Panel):
    """Reusable per-language configuration panel (synthesizer, voice, locale, rate, boost, volume)."""

    def __init__(
        self,
        parent: wx.Window,
        dialog: "TSMSettingsDialog",
        lang_code: str,
        is_primary: bool,
    ) -> None:
        super().__init__(parent)
        self._dialog = dialog
        self.lang_code = lang_code
        self._is_primary = is_primary
        self._ja_ui = is_japanese_ui()

        main_sizer = wx.BoxSizer(wx.VERTICAL)
        helper = guiHelper.BoxSizerHelper(self, sizer=main_sizer)

        synth_labels = [desc for _name, desc in dialog.synth_choices]
        self._synth_ctrl = helper.addLabeledControl(
            _("&Synthesizer:"),
            wx.Choice,
            choices=synth_labels,
        )
        configured_synth = get_str(f"synth_{lang_code}")
        _select_by_value(self._synth_ctrl, dialog.synth_choices, configured_synth)
        self._synth_ctrl.Bind(wx.EVT_CHOICE, self._on_synth_changed)

        self._voice_options: list[tuple[str, str]] = []
        self._voice_ctrl = helper.addLabeledControl(
            _("&Voice:"),
            wx.Choice,
            choices=[_("Auto (engine default / LangChange)")],
        )
        self._populate_voices(configured_synth, get_str(f"voice_{lang_code}"))

        self._locale_choices = get_locale_choices(lang_code, self._ja_ui)
        self._locale_ctrl = helper.addLabeledControl(
            _("&Locale (for automatic voice switching):"),
            wx.Choice,
            choices=[label for _tag, label in self._locale_choices],
        )
        _select_by_value(
            self._locale_ctrl, self._locale_choices, locale_for_lang(lang_code)
        )

        self._rate_ctrl = helper.addLabeledControl(
            _("&Rate (0 to 100):"),
            wx.SpinCtrl,
            min=0,
            max=100,
            initial=get_int(f"rate_{lang_code}", 50),
        )

        self._rate_boost_cb = helper.addItem(
            wx.CheckBox(self, label=_("Rate &boost"))
        )
        self._rate_boost_cb.SetValue(get_bool(f"rateBoost_{lang_code}", False))

        self._volume_ctrl = helper.addLabeledControl(
            _("V&olume (0 to 100):"),
            wx.SpinCtrl,
            min=0,
            max=100,
            initial=get_int(f"volume_{lang_code}", 100),
        )

        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)
        self._test_btn = wx.Button(self, label=_("&Test voice"))
        self._test_btn.Bind(wx.EVT_BUTTON, self._on_test_clicked)
        btn_sizer.Add(self._test_btn, flag=wx.RIGHT, border=8)

        self._remove_btn = wx.Button(self, label=_("Re&move this language"))
        self._remove_btn.Bind(wx.EVT_BUTTON, self._on_remove_clicked)
        btn_sizer.Add(self._remove_btn)
        helper.addItem(btn_sizer)

        self.set_primary(is_primary)
        self.SetSizer(main_sizer)

    def set_primary(self, is_primary: bool) -> None:
        self._is_primary = is_primary
        self._remove_btn.Show(not is_primary)
        self.Layout()

    def _get_selected_synth(self) -> str:
        idx = self._synth_ctrl.GetSelection()
        if 0 <= idx < len(self._dialog.synth_choices):
            return self._dialog.synth_choices[idx][0]
        return ""

    def _get_selected_voice(self) -> str:
        idx = self._voice_ctrl.GetSelection()
        if 0 <= idx < len(self._voice_options):
            return self._voice_options[idx][0]
        return ""

    def _get_selected_locale(self) -> str:
        idx = self._locale_ctrl.GetSelection()
        if 0 <= idx < len(self._locale_choices):
            return self._locale_choices[idx][0]
        return locale_for_lang(self.lang_code)

    def _populate_voices(self, synth_name: str, selected_voice: str) -> None:
        voices = [("", _("Auto (engine default / LangChange)"))] + self._dialog.get_voices_cached(
            synth_name
        )
        if selected_voice and not any(v_id == selected_voice for v_id, _name in voices):
            voices.append((selected_voice, selected_voice))
        self._voice_options = voices
        self._voice_ctrl.Clear()
        for _v_id, display in voices:
            self._voice_ctrl.Append(display)
        _select_by_value(self._voice_ctrl, voices, selected_voice)

    def _on_synth_changed(self, evt) -> None:
        self._populate_voices(self._get_selected_synth(), "")

    def _on_test_clicked(self, evt) -> None:
        _preview_language_voice(
            lang=self.lang_code,
            synth_name=self._get_selected_synth(),
            voice=self._get_selected_voice(),
            locale_tag=self._get_selected_locale(),
            rate=int(self._rate_ctrl.GetValue()),
            rate_boost=bool(self._rate_boost_cb.GetValue()),
            volume=int(self._volume_ctrl.GetValue()),
        )

    def _on_remove_clicked(self, evt) -> None:
        self._dialog.remove_language(self.lang_code)

    def save_to_config(self, conf) -> None:
        code = self.lang_code
        conf[f"synth_{code}"] = self._get_selected_synth()
        conf[f"voice_{code}"] = self._get_selected_voice()
        selected_locale = self._get_selected_locale()
        conf[f"locale_{code}"] = selected_locale
        if code == "fr":
            conf["frenchLocale"] = selected_locale
        conf[f"rate_{code}"] = int(self._rate_ctrl.GetValue())
        conf[f"rateBoost_{code}"] = bool(self._rate_boost_cb.GetValue())
        conf[f"volume_{code}"] = int(self._volume_ctrl.GetValue())


class TSMSettingsDialog(wx.Dialog):
    """NVDA-style multi-category settings dialog for Trilingual Speech Manager."""

    def __init__(self, parent: Optional[wx.Window] = None) -> None:
        ensure_config_spec()
        super().__init__(
            parent,
            title=_("Trilingual Speech Manager Settings"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self._ja_ui = is_japanese_ui()
        self.primary_lang: str = get_primary_language()
        self.enabled_langs: list[str] = list(get_enabled_languages())

        raw_synths = [
            (name, desc)
            for name, desc in synthDriverHandler.getSynthList()
            if name not in ("tsm", "TSM", "silence")
        ]
        self.synth_choices: list[tuple[str, str]] = [("", _("(Auto select)"))] + raw_synths
        self._voice_cache: dict[str, list[tuple[str, str]]] = {}

        outer_sizer = wx.BoxSizer(wx.VERTICAL)
        content_sizer = wx.BoxSizer(wx.HORIZONTAL)

        # Left pane: category list (matches NVDA Settings dialog)
        left_sizer = wx.BoxSizer(wx.VERTICAL)
        cat_label = wx.StaticText(self, label=_("&Categories:"))
        left_sizer.Add(cat_label, flag=wx.BOTTOM, border=4)

        self._cat_list = wx.ListBox(self, size=(220, 360), style=wx.LB_SINGLE)
        self._cat_list.Bind(wx.EVT_LISTBOX, self._on_category_selected)
        left_sizer.Add(self._cat_list, proportion=1, flag=wx.EXPAND)
        content_sizer.Add(left_sizer, flag=wx.EXPAND | wx.RIGHT, border=12)

        # Right pane: container hosting General + per-language pages
        self._page_container = wx.Panel(self)
        self._page_sizer = wx.BoxSizer(wx.VERTICAL)
        self._page_container.SetSizer(self._page_sizer)
        content_sizer.Add(self._page_container, proportion=1, flag=wx.EXPAND)

        outer_sizer.Add(content_sizer, proportion=1, flag=wx.EXPAND | wx.ALL, border=12)

        # Bottom buttons: OK / Cancel / Apply
        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)
        ok_btn = wx.Button(self, wx.ID_OK, label=_("OK"))
        ok_btn.SetDefault()
        cancel_btn = wx.Button(self, wx.ID_CANCEL, label=_("Cancel"))
        apply_btn = wx.Button(self, wx.ID_APPLY, label=_("&Apply"))

        ok_btn.Bind(wx.EVT_BUTTON, self._on_ok)
        cancel_btn.Bind(wx.EVT_BUTTON, self._on_cancel)
        apply_btn.Bind(wx.EVT_BUTTON, self._on_apply)

        btn_sizer.AddStretchSpacer()
        btn_sizer.Add(ok_btn, flag=wx.RIGHT, border=6)
        btn_sizer.Add(cancel_btn, flag=wx.RIGHT, border=6)
        btn_sizer.Add(apply_btn)
        outer_sizer.Add(btn_sizer, flag=wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, border=12)

        self.SetEscapeId(wx.ID_CANCEL)
        self.Bind(wx.EVT_CLOSE, self._on_close)
        self.Bind(wx.EVT_CHAR_HOOK, self._on_char_hook)

        # Build pages
        self._general_page = _GeneralSettingsPage(self._page_container, self)
        self._page_sizer.Add(self._general_page, proportion=1, flag=wx.EXPAND)

        self._lang_pages: dict[str, _LanguageSettingsPage] = {}
        for code in self.enabled_langs:
            self._ensure_lang_page(code)

        # Ordered list of category keys: ["general", <primary>, <extra1>, ...]
        self._category_keys: list[str] = []
        self._rebuild_category_list(select_key="general")

        self.SetSizerAndFit(outer_sizer)
        self.SetMinSize((680, 440))
        self.CentreOnScreen()
        self._cat_list.SetFocus()

    def get_voices_cached(self, synth_name: str) -> list[tuple[str, str]]:
        if not synth_name:
            return []
        if synth_name not in self._voice_cache:
            self._voice_cache[synth_name] = _query_voices_for_synth(synth_name)
        return self._voice_cache[synth_name]

    def _ensure_lang_page(self, lang_code: str) -> _LanguageSettingsPage:
        page = self._lang_pages.get(lang_code)
        if page is None:
            page = _LanguageSettingsPage(
                self._page_container,
                self,
                lang_code=lang_code,
                is_primary=(lang_code == self.primary_lang),
            )
            page.Hide()
            self._page_sizer.Add(page, proportion=1, flag=wx.EXPAND)
            self._lang_pages[lang_code] = page
        else:
            page.set_primary(lang_code == self.primary_lang)
        return page

    def _format_category_label(self, key: str) -> str:
        if key == "general":
            return _("General")
        name = get_language_display_name(key, self._ja_ui)
        if key == self.primary_lang:
            return _("{name} (Primary)").format(name=name)
        return name

    def _rebuild_category_list(self, select_key: str) -> None:
        self._category_keys = ["general"] + list(self.enabled_langs)
        self._cat_list.Clear()
        for key in self._category_keys:
            self._cat_list.Append(self._format_category_label(key))

        for code, page in self._lang_pages.items():
            page.set_primary(code == self.primary_lang)

        try:
            sel_idx = self._category_keys.index(select_key)
        except ValueError:
            sel_idx = 0
        self._cat_list.SetSelection(sel_idx)
        self._show_page(self._category_keys[sel_idx])

    def _show_page(self, key: str) -> None:
        self._general_page.Show(key == "general")
        for code, page in self._lang_pages.items():
            page.Show(code == key and code in self.enabled_langs)
        self._page_container.Layout()
        self.Layout()

    def _on_category_selected(self, evt) -> None:
        idx = self._cat_list.GetSelection()
        if 0 <= idx < len(self._category_keys):
            self._show_page(self._category_keys[idx])

    def _on_char_hook(self, evt: wx.KeyEvent) -> None:
        if evt.AltDown() and not evt.ControlDown() and not evt.ShiftDown():
            key_code = evt.GetKeyCode()
            if key_code in (ord("T"), ord("t")):
                idx = self._cat_list.GetSelection()
                if 0 <= idx < len(self._category_keys):
                    key = self._category_keys[idx]
                    page = self._lang_pages.get(key)
                    if page is not None and key in self.enabled_langs:
                        page._on_test_clicked(None)
                        return
        evt.Skip()

    def change_primary_language(self, new_primary: str) -> None:
        if new_primary == self.primary_lang:
            return
        if new_primary in self.enabled_langs:
            self.enabled_langs.remove(new_primary)
        elif len(self.enabled_langs) >= MAX_ENABLED_LANGUAGES:
            # Replace the old primary language slot when already at the 10-language cap.
            if self.primary_lang in self.enabled_langs:
                self.enabled_langs.remove(self.primary_lang)
        self.primary_lang = new_primary
        self.enabled_langs.insert(0, new_primary)
        self._ensure_lang_page(new_primary)
        self._general_page.refresh_dynamic_controls()
        self._rebuild_category_list(select_key="general")

    def add_language(self, lang_code: str) -> None:
        if lang_code in self.enabled_langs:
            self._rebuild_category_list(select_key=lang_code)
            return
        if len(self.enabled_langs) >= MAX_ENABLED_LANGUAGES:
            ui.message(
                _("Maximum of {max} languages reached.").format(max=MAX_ENABLED_LANGUAGES)
            )
            return
        self.enabled_langs.append(lang_code)
        self._ensure_lang_page(lang_code)
        self._general_page.refresh_dynamic_controls()
        self._rebuild_category_list(select_key=lang_code)
        self._cat_list.SetFocus()
        name = get_language_display_name(lang_code, self._ja_ui)
        ui.message(_("Added language: {name}").format(name=name))

    def remove_language(self, lang_code: str) -> None:
        if lang_code == self.primary_lang:
            ui.message(_("Cannot remove the primary language."))
            return
        if lang_code not in self.enabled_langs:
            return
        self.enabled_langs.remove(lang_code)
        self._general_page.refresh_dynamic_controls()
        self._rebuild_category_list(select_key="general")
        self._cat_list.SetFocus()
        name = get_language_display_name(lang_code, self._ja_ui)
        ui.message(_("Removed language: {name}").format(name=name))

    def _save_all(self) -> None:
        conf = get_config()
        save_enabled_languages(self.enabled_langs, primary_lang=self.primary_lang)
        self._general_page.save_to_config(conf)
        for code in self.enabled_langs:
            page = self._lang_pages.get(code)
            if page is not None:
                page.save_to_config(conf)

        cur = synthDriverHandler.getSynth()
        if cur is not None and cur.name == "tsm":
            if hasattr(cur, "needs_synth_reload") and cur.needs_synth_reload():
                try:
                    synthDriverHandler.setSynth("tsm")
                except Exception as err:
                    log.error(
                        "TSM: Failed to reload synthesizer after settings change",
                        exc_info=True,
                    )
                    try:
                        gui.message.MessageDialog.alert(
                            _("Failed to reload Trilingual Speech Manager: {error}").format(
                                error=err
                            ),
                            _("Trilingual Speech Manager"),
                        )
                    except Exception:
                        pass
            elif hasattr(cur, "apply_runtime_settings"):
                cur.apply_runtime_settings()

    def _on_apply(self, evt) -> None:
        self._save_all()

    def _on_ok(self, evt) -> None:
        self._save_all()
        self._cleanup_and_destroy()

    def _on_cancel(self, evt) -> None:
        self._cleanup_and_destroy()

    def _on_close(self, evt) -> None:
        self._cleanup_and_destroy()

    def _cleanup_and_destroy(self) -> None:
        global _active_dialog
        if _active_dialog is self:
            _active_dialog = None
        if not self.IsBeingDeleted():
            self.Destroy()


def open_tsm_settings_dialog(parent: Optional[wx.Window] = None) -> None:
    """Open (or focus) the multi-category TSM Settings dialog."""
    global _active_dialog
    if _active_dialog is not None:
        try:
            _active_dialog.Raise()
            _active_dialog.SetFocus()
            return
        except Exception:
            _active_dialog = None

    owner = parent if parent is not None else gui.mainFrame
    dlg = TSMSettingsDialog(owner)
    _active_dialog = dlg
    dlg.Show()
    dlg.Raise()
