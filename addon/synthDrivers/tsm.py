# synthDrivers/tsm.py
# Trilingual Speech Manager (TSM) SynthDriver for NVDA.
# Clean-room implementation supporting up to 10 active languages with
# shared synthesizer pooling, per-language voice overrides, independent rates/volumes,
# and per-language rate boost control.

from __future__ import annotations

from collections import OrderedDict
import queue
import threading
from typing import Any, Optional

from logHandler import log
import speech
from speech.commands import IndexCommand, LangChangeCommand
import synthDriverHandler

try:
    from speech import extensions as speechExtensions
except ImportError:
    speechExtensions = None

from ._tsmCore.config_spec import (
    ensure_config_spec,
    get_bool,
    get_enabled_languages,
    get_int,
    get_primary_language,
    get_str,
    locale_for_lang,
    resolve_default_synth,
    set_value,
)
from ._tsmCore.lang_detector import (
    DetectionOptions,
    normalize_lang_code,
    transform_speech_sequence,
)
from ._tsmCore.languages import get_language_spec


ensure_config_spec()


class TSMInitializationError(Exception):
    """Raised when TSM cannot initialize any required underlying synthesizer."""


class _SpeechWorker(threading.Thread):
    def __init__(self, task_queue: queue.Queue):
        super().__init__(name="TSM.SpeechWorker", daemon=True)
        self._queue = task_queue

    def run(self) -> None:
        while True:
            item = self._queue.get()
            func, args, kwargs = item
            try:
                if func is None:
                    return
                func(*args, **kwargs)
            except Exception:
                log.error("TSM worker failed while executing speech task", exc_info=True)
            finally:
                self._queue.task_done()


class SynthDriver(synthDriverHandler.SynthDriver):
    name = "tsm"
    description = "Trilingual Speech Manager"
    supportedSettings = (
        synthDriverHandler.SynthDriver.RateSetting(),
        synthDriverHandler.SynthDriver.RateBoostSetting(),
        synthDriverHandler.SynthDriver.PitchSetting(),
        synthDriverHandler.SynthDriver.VolumeSetting(),
    )
    supportedCommands = {IndexCommand, LangChangeCommand}
    supportedNotifications = {
        synthDriverHandler.synthIndexReached,
        synthDriverHandler.synthDoneSpeaking,
    }

    @classmethod
    def check(cls) -> bool:
        return True

    def __init__(self) -> None:
        ensure_config_spec()
        self._initializing: bool = False
        self._primary_lang: str = get_primary_language()
        self._enabled_langs: list[str] = get_enabled_languages()
        self._lang_rates: dict[str, int] = {
            lang: self._clamp_percent(get_int(f"rate_{lang}", 50))
            for lang in self._enabled_langs
        }
        self._lang_rate_boosts: dict[str, bool] = {
            lang: get_bool(f"rateBoost_{lang}", False)
            for lang in self._enabled_langs
        }
        self._lang_volumes: dict[str, int] = {
            lang: self._clamp_percent(get_int(f"volume_{lang}", 100))
            for lang in self._enabled_langs
        }
        self._rate: int = self._lang_rates.get(self._primary_lang, 50)
        self._rate_boost: bool = self._lang_rate_boosts.get(self._primary_lang, False)
        self._pitch: int = 50
        self._volume: int = self._lang_volumes.get(self._primary_lang, 100)
        self._last_lang: str = self._primary_lang
        self._cur_synth: Optional[synthDriverHandler.SynthDriver] = None
        self._lock = threading.RLock()
        self._done = threading.Event()
        self._cancel_gen: int = 0
        self._queue: queue.Queue = queue.Queue()
        self._worker: Optional[_SpeechWorker] = None

        # Mapping from internal lang code -> synth driver identifier.
        self._lang_synth_name: dict[str, str] = {}
        # Shared synth pool: synth driver identifier -> single SynthDriver instance.
        self._synth_pool: dict[str, synthDriverHandler.SynthDriver] = {}
        # Remember each pooled synth's initial voice so we can restore it when switching
        # back to "Auto (engine default / LangChange)" mode.
        self._default_voice: dict[str, Optional[str]] = {}
        self._last_applied_voice: dict[str, Optional[str]] = {}
        self._last_applied_rate: dict[str, Optional[int]] = {}
        self._last_applied_rate_boost: dict[str, Optional[bool]] = {}
        self._last_applied_pitch: dict[str, Optional[int]] = {}
        self._last_applied_volume: dict[str, Optional[int]] = {}

        self._filter_registered = False
        self._fallback_orig_speak = None

        self._load_synths_from_config()

        synthDriverHandler.synthDoneSpeaking.register(self._on_done)
        synthDriverHandler.synthIndexReached.register(self._on_index)

        self._worker = _SpeechWorker(self._queue)
        self._worker.start()

        self._register_speech_filter()

    def initSettings(self, *args, **kwargs) -> None:
        self._initializing = True
        try:
            super().initSettings(*args, **kwargs)
        finally:
            self._sync_lang_settings_from_config()
            self._initializing = False

    def _get_detection_options(self) -> DetectionOptions:
        enabled = tuple(self._enabled_langs)
        locales = tuple((lang, locale_for_lang(lang)) for lang in enabled)
        return DetectionOptions(
            strategy=get_str("strategy", "sentence") or "sentence",
            detection_mode=get_str("detectionMode", "auto") or "auto",
            default_latin_lang=get_str("defaultLatinLanguage", "en") or "en",
            french_locale=locale_for_lang("fr"),
            respect_markup_lang=get_bool("respectMarkupLang", True),
            context_carry_over=get_bool("contextCarryOver", True),
            enabled_languages=enabled,
            primary_lang=self._primary_lang,
            locales=locales,
        )

    def _load_synths_from_config(self) -> None:
        available = [
            name for name, _desc in synthDriverHandler.getSynthList() if name != self.name
        ]
        self._primary_lang = get_primary_language()
        self._enabled_langs = get_enabled_languages()

        lang_synth_name: dict[str, str] = {}
        for lang in self._enabled_langs:
            configured = get_str(f"synth_{lang}")
            if configured and configured != self.name and configured in available:
                lang_synth_name[lang] = configured
            else:
                if configured and configured not in available:
                    log.warning(
                        f"TSM: Configured synth '{configured}' for '{lang}' is unavailable; using fallback."
                    )
                lang_synth_name[lang] = resolve_default_synth(lang, available)

        synth_pool: dict[str, synthDriverHandler.SynthDriver] = {}
        default_voice: dict[str, Optional[str]] = {}

        for synth_name in dict.fromkeys(lang_synth_name.values()):
            try:
                driver_cls = synthDriverHandler._getSynthDriver(synth_name)
                instance = driver_cls()
                instance.initSettings()
                synth_pool[synth_name] = instance
                try:
                    default_voice[synth_name] = getattr(instance, "voice", None)
                except Exception:
                    default_voice[synth_name] = None
            except Exception as err:
                for opened in synth_pool.values():
                    try:
                        opened.terminate()
                    except Exception:
                        pass
                raise TSMInitializationError(
                    f"Failed to initialize synthesizer '{synth_name}': {err}"
                ) from err

        self._lang_synth_name = lang_synth_name
        self._synth_pool = synth_pool
        self._default_voice = default_voice
        self._last_applied_voice = dict(default_voice)
        self._clear_applied_param_caches()
        log.info(f"TSM initialized synths: {self._lang_synth_name}")

    def _register_speech_filter(self) -> None:
        if speechExtensions is not None and hasattr(speechExtensions, "filter_speechSequence"):
            speechExtensions.filter_speechSequence.register(self._filter_speech_sequence)
            self._filter_registered = True
            log.debug("TSM registered speech.extensions.filter_speechSequence handler.")
        else:
            self._fallback_orig_speak = speech.speech.speak

            def _wrapped_speak(speechSequence, *args, **kwargs):
                filtered = self._filter_speech_sequence(speechSequence)
                return self._fallback_orig_speak(filtered, *args, **kwargs)

            speech.speech.speak = _wrapped_speak
            log.warning("TSM fell back to wrapping speech.speech.speak.")

    def _unregister_speech_filter(self) -> None:
        if self._filter_registered and speechExtensions is not None:
            try:
                speechExtensions.filter_speechSequence.unregister(self._filter_speech_sequence)
            except Exception:
                log.debug("TSM filter_speechSequence unregister ignored", exc_info=True)
            self._filter_registered = False
        if self._fallback_orig_speak is not None:
            speech.speech.speak = self._fallback_orig_speak
            self._fallback_orig_speak = None

    def _filter_speech_sequence(self, value, **kwargs):
        """NVDA filter_speechSequence callback: tag sequence with enabled TSM LangChangeCommands."""
        try:
            if synthDriverHandler.getSynth() is not self:
                return value
            options = self._get_detection_options()
            return transform_speech_sequence(
                value,
                options=options,
                last_lang=self._last_lang,
                lang_command_cls=LangChangeCommand,
                index_command_cls=IndexCommand,
            )
        except Exception:
            log.error("TSM failed to filter speech sequence", exc_info=True)
            return value

    def get_pooled_synth(self, synth_name: str) -> Optional[synthDriverHandler.SynthDriver]:
        """Allow the settings UI to inspect voices of an already-loaded synth without re-opening it."""
        return self._synth_pool.get(synth_name)

    def _clear_applied_param_caches(self, synth_name: Optional[str] = None) -> None:
        if synth_name is None:
            self._last_applied_rate.clear()
            self._last_applied_rate_boost.clear()
            self._last_applied_pitch.clear()
            self._last_applied_volume.clear()
        else:
            self._last_applied_rate.pop(synth_name, None)
            self._last_applied_rate_boost.pop(synth_name, None)
            self._last_applied_pitch.pop(synth_name, None)
            self._last_applied_volume.pop(synth_name, None)

    def _sync_lang_settings_from_config(self) -> None:
        with self._lock:
            self._primary_lang = get_primary_language()
            self._enabled_langs = get_enabled_languages()
            if self._last_lang not in self._enabled_langs:
                self._last_lang = self._primary_lang
            self._lang_rates = {
                lang: self._clamp_percent(get_int(f"rate_{lang}", 50))
                for lang in self._enabled_langs
            }
            self._lang_rate_boosts = {
                lang: get_bool(f"rateBoost_{lang}", False)
                for lang in self._enabled_langs
            }
            self._lang_volumes = {
                lang: self._clamp_percent(get_int(f"volume_{lang}", 100))
                for lang in self._enabled_langs
            }
            self._rate = self._lang_rates.get(self._primary_lang, 50)
            self._rate_boost = self._lang_rate_boosts.get(self._primary_lang, False)
            self._volume = self._lang_volumes.get(self._primary_lang, 100)
            self._clear_applied_param_caches()

    def apply_runtime_settings(self) -> None:
        """Apply rate/volume/voice/detection updates that do not require reloading synth drivers."""
        self._sync_lang_settings_from_config()
        try:
            import config

            speech_conf = config.conf.get("speech")
            if speech_conf is not None and self.name in speech_conf:
                speech_conf[self.name]["rate"] = self._rate
                speech_conf[self.name]["rateBoost"] = self._rate_boost
                speech_conf[self.name]["volume"] = self._volume
        except Exception:
            pass

    def needs_synth_reload(self) -> bool:
        """Return True if the active language list or any synthesizer assignment changed."""
        new_primary = get_primary_language()
        new_enabled = get_enabled_languages()
        if new_primary != self._primary_lang or new_enabled != self._enabled_langs:
            return True

        available = [
            name for name, _desc in synthDriverHandler.getSynthList() if name != self.name
        ]
        for lang in new_enabled:
            configured = get_str(f"synth_{lang}")
            desired = (
                configured
                if (configured and configured != self.name and configured in available)
                else resolve_default_synth(lang, available)
            )
            if self._lang_synth_name.get(lang) != desired:
                return True
        return False

    def speak_test_sample(
        self,
        *,
        lang: str,
        synth_name: str,
        voice: str,
        rate: int,
        rate_boost: bool,
        volume: int,
        locale_tag: str,
        text: str,
    ) -> bool:
        """
        Speak a preview sample using a pooled synthesizer without persisting changes.
        Returns True if handled via the active pool, or False if the synth is not pooled.
        """
        available = [
            name for name, _desc in synthDriverHandler.getSynthList() if name != self.name
        ]
        resolved_synth = (
            synth_name
            if (synth_name and synth_name != self.name and synth_name in available)
            else resolve_default_synth(lang, available)
        )
        if resolved_synth not in self._synth_pool:
            return False

        self.cancel()
        gen = self._cancel_gen
        self._enqueue(
            self._speak_test_chunk,
            gen,
            resolved_synth,
            voice,
            self._clamp_percent(rate),
            bool(rate_boost),
            self._clamp_percent(volume),
            locale_tag,
            text,
        )
        return True

    def _speak_test_chunk(
        self,
        gen: int,
        synth_name: str,
        voice: str,
        rate: int,
        rate_boost: bool,
        volume: int,
        locale_tag: str,
        text: str,
    ) -> None:
        if gen != self._cancel_gen or not text.strip():
            return
        with self._lock:
            if gen != self._cancel_gen:
                return
            synth = self._synth_pool.get(synth_name)
            if synth is None:
                return
            self._done.clear()
            out_seq: list[Any] = [text]
            if voice:
                try:
                    synth.voice = voice
                    self._last_applied_voice[synth_name] = voice
                except Exception:
                    log.debug(f"TSM test voice '{voice}' failed", exc_info=True)
            else:
                default_voice = self._default_voice.get(synth_name)
                if default_voice is not None:
                    try:
                        synth.voice = default_voice
                        self._last_applied_voice[synth_name] = default_voice
                    except Exception:
                        pass
                if LangChangeCommand in getattr(synth, "supportedCommands", ()):
                    out_seq.insert(0, LangChangeCommand(locale_tag))

            if self._synth_supports_setting(synth, "rateBoost"):
                try:
                    synth.rateBoost = rate_boost
                except Exception:
                    pass
            if self._synth_supports_setting(synth, "rate"):
                try:
                    synth.rate = rate
                except Exception:
                    pass
            if self._synth_supports_setting(synth, "pitch"):
                try:
                    synth.pitch = self._pitch
                except Exception:
                    pass
            if self._synth_supports_setting(synth, "volume"):
                try:
                    synth.volume = volume
                except Exception:
                    pass

            # Invalidate caches so normal speech immediately restores configured values.
            self._clear_applied_param_caches(synth_name)
            self._cur_synth = synth
            try:
                synth.speak(out_seq)
            except Exception:
                log.error(f"TSM: Test speak failed on '{synth_name}'", exc_info=True)
                self._done.set()
                return
        self._done.wait()

    def terminate(self) -> None:
        self._unregister_speech_filter()
        self.cancel()
        if self._worker is not None:
            self._queue.put((None, (), {}))
            self._worker.join(timeout=2.0)
            self._worker = None
        synthDriverHandler.synthDoneSpeaking.unregister(self._on_done)
        synthDriverHandler.synthIndexReached.unregister(self._on_index)
        for synth in self._synth_pool.values():
            try:
                synth.terminate()
            except Exception:
                log.error("TSM failed to terminate underlying synth", exc_info=True)
        self._synth_pool.clear()
        self._lang_synth_name.clear()
        super().terminate()

    def _enqueue(self, func, *args, **kwargs) -> None:
        self._queue.put((func, args, kwargs))

    def speak(self, speechSequence) -> None:
        gen = self._cancel_gen
        enabled_set = set(self._enabled_langs)

        cur_lang = self._last_lang if self._last_lang in enabled_set else self._primary_lang
        cur_locale = locale_for_lang(cur_lang)
        chunk: list[Any] = []

        for item in speechSequence:
            if isinstance(item, LangChangeCommand):
                raw = item.lang
                base = normalize_lang_code(raw)
                if base in enabled_set:
                    next_lang = base
                else:
                    next_lang = cur_lang

                if raw and base == next_lang and "_" in raw.replace("-", "_"):
                    next_locale = raw.replace("-", "_")
                else:
                    next_locale = locale_for_lang(next_lang)

                if next_lang != cur_lang or next_locale != cur_locale:
                    if chunk:
                        self._enqueue(self._speak_chunk, gen, cur_lang, cur_locale, chunk[:])
                        chunk = []
                    cur_lang = next_lang
                    cur_locale = next_locale
                    self._last_lang = cur_lang
            elif isinstance(item, (IndexCommand, str)):
                chunk.append(item)

        if chunk:
            self._enqueue(self._speak_chunk, gen, cur_lang, cur_locale, chunk[:])
        self._enqueue(self._notify_done, gen)

    @staticmethod
    def _clamp_percent(value: int) -> int:
        return max(0, min(100, int(value)))

    @staticmethod
    def _synth_supports_setting(synth: Any, setting_id: str) -> bool:
        settings = getattr(synth, "supportedSettings", None)
        if settings:
            for setting in settings:
                if getattr(setting, "id", None) == setting_id:
                    return True
            return False
        return hasattr(synth, setting_id)

    def _prepare_synth_for_chunk(
        self, lang: str, locale_tag: str, seq: list[Any]
    ) -> tuple[synthDriverHandler.SynthDriver, list[Any]]:
        target_lang = lang if lang in self._lang_synth_name else self._primary_lang
        synth_name = self._lang_synth_name[target_lang]
        synth = self._synth_pool[synth_name]

        # 1. Apply explicit voice override OR restore default voice before setting speech params,
        # because some engines reset rate/pitch/volume when switching voices.
        configured_voice = get_str(f"voice_{target_lang}")
        out_seq = list(seq)
        voice_changed = False

        if configured_voice:
            if self._last_applied_voice.get(synth_name) != configured_voice:
                try:
                    synth.voice = configured_voice
                    self._last_applied_voice[synth_name] = configured_voice
                    voice_changed = True
                except Exception:
                    log.warning(
                        f"TSM: Failed to select voice '{configured_voice}' on '{synth_name}'",
                        exc_info=True,
                    )
        else:
            default_voice = self._default_voice.get(synth_name)
            if (
                default_voice is not None
                and self._last_applied_voice.get(synth_name) != default_voice
            ):
                try:
                    synth.voice = default_voice
                    self._last_applied_voice[synth_name] = default_voice
                    voice_changed = True
                except Exception:
                    log.debug(
                        f"TSM: Failed to restore default voice on '{synth_name}'",
                        exc_info=True,
                    )

            supported_cmds = getattr(synth, "supportedCommands", ())
            if LangChangeCommand in supported_cmds:
                out_seq.insert(0, LangChangeCommand(locale_tag))

        if voice_changed:
            self._clear_applied_param_caches(synth_name)

        # 2. Apply per-language rateBoost, per-language rate, pitch, and per-language volume.
        eff_rate_boost = bool(self._lang_rate_boosts.get(target_lang, self._rate_boost))
        if (
            self._synth_supports_setting(synth, "rateBoost")
            and self._last_applied_rate_boost.get(synth_name) != eff_rate_boost
        ):
            try:
                synth.rateBoost = eff_rate_boost
                self._last_applied_rate_boost[synth_name] = eff_rate_boost
                self._last_applied_rate.pop(synth_name, None)
            except Exception:
                log.debug(
                    f"TSM: Failed to set rateBoost on '{synth_name}'",
                    exc_info=True,
                )

        eff_rate = self._clamp_percent(self._lang_rates.get(target_lang, self._rate))
        if (
            self._synth_supports_setting(synth, "rate")
            and self._last_applied_rate.get(synth_name) != eff_rate
        ):
            try:
                synth.rate = eff_rate
                self._last_applied_rate[synth_name] = eff_rate
            except Exception:
                log.debug(
                    f"TSM: Failed to set rate on '{synth_name}'",
                    exc_info=True,
                )

        eff_pitch = self._clamp_percent(self._pitch)
        if (
            self._synth_supports_setting(synth, "pitch")
            and self._last_applied_pitch.get(synth_name) != eff_pitch
        ):
            try:
                synth.pitch = eff_pitch
                self._last_applied_pitch[synth_name] = eff_pitch
            except Exception:
                log.debug(
                    f"TSM: Failed to set pitch on '{synth_name}'",
                    exc_info=True,
                )

        eff_vol = self._clamp_percent(self._lang_volumes.get(target_lang, self._volume))
        if (
            self._synth_supports_setting(synth, "volume")
            and self._last_applied_volume.get(synth_name) != eff_vol
        ):
            try:
                synth.volume = eff_vol
                self._last_applied_volume[synth_name] = eff_vol
            except Exception:
                log.debug(
                    f"TSM: Failed to set volume on '{synth_name}'",
                    exc_info=True,
                )

        return synth, out_seq

    def _speak_chunk(self, gen: int, lang: str, locale_tag: str, seq: list[Any]) -> None:
        if gen != self._cancel_gen:
            return
        if not any(isinstance(item, str) and item.strip() for item in seq):
            for item in seq:
                if isinstance(item, IndexCommand):
                    synthDriverHandler.synthIndexReached.notify(synth=self, index=item.index)
            return

        with self._lock:
            if gen != self._cancel_gen:
                return
            self._done.clear()
            synth, prepared_seq = self._prepare_synth_for_chunk(lang, locale_tag, seq)
            self._cur_synth = synth
            try:
                synth.speak(prepared_seq)
            except Exception:
                log.error(f"TSM: Underlying synth '{synth.name}' failed to speak", exc_info=True)
                self._done.set()
                return
        self._done.wait()

    def cancel(self) -> None:
        with self._lock:
            self._cancel_gen += 1
        try:
            while True:
                self._queue.get_nowait()
                self._queue.task_done()
        except queue.Empty:
            pass

        for synth in self._synth_pool.values():
            try:
                synth.cancel()
            except Exception:
                pass
        self._done.set()

    def _on_done(self, synth=None) -> None:
        if synth is self:
            return
        with self._lock:
            if synth is self._cur_synth:
                self._done.set()

    def _notify_done(self, gen: int) -> None:
        if gen != self._cancel_gen:
            return
        synthDriverHandler.synthDoneSpeaking.notify(synth=self)

    def _on_index(self, synth=None, index=None) -> None:
        if synth is self:
            return
        synthDriverHandler.synthIndexReached.notify(synth=self, index=index)

    @property
    def language(self) -> str:
        return locale_for_lang(self._last_lang)

    def _get_availableLanguages(self) -> set[str]:
        """Report all currently enabled TSM languages and locales to NVDA's languageHandling."""
        langs: set[str] = set()
        for code in self._enabled_langs:
            langs.add(code)
            configured_loc = locale_for_lang(code)
            if configured_loc:
                langs.add(configured_loc)
            spec = get_language_spec(code)
            if spec is not None:
                langs.add(spec.default_locale)
                for loc_tag, _en, _ja in spec.locale_choices:
                    langs.add(loc_tag)
        return langs

    def _getAvailableVoices(self) -> OrderedDict:
        """Provide virtual voice entries so NVDA's base SynthDriver never raises NotImplementedError."""
        voices: OrderedDict = OrderedDict()
        voice_info_cls = getattr(synthDriverHandler, "VoiceInfo", None)
        for code in self._enabled_langs:
            loc = locale_for_lang(code)
            if voice_info_cls is not None:
                voices[code] = voice_info_cls(code, f"TSM ({code})", loc)
            else:
                voices[code] = (code, f"TSM ({code})", loc)
        if not voices:
            loc = locale_for_lang(self._primary_lang)
            if voice_info_cls is not None:
                voices["default"] = voice_info_cls("default", self.description, loc)
            else:
                voices["default"] = ("default", self.description, loc)
        return voices

    def _get_rate(self) -> int:
        return self._rate

    def _set_rate(self, value: int) -> None:
        new_rate = self._clamp_percent(value)
        with self._lock:
            if self._initializing:
                self._rate = new_rate
                self._last_applied_rate.clear()
                return
            delta = new_rate - self._rate
            self._rate = new_rate
            if delta != 0:
                for lang in self._enabled_langs:
                    updated = self._clamp_percent(self._lang_rates.get(lang, 50) + delta)
                    self._lang_rates[lang] = updated
                    set_value(f"rate_{lang}", updated)
            self._last_applied_rate.clear()

    def _get_rateBoost(self) -> bool:
        return self._rate_boost

    def _set_rateBoost(self, enable: bool) -> None:
        new_boost = bool(enable)
        with self._lock:
            self._rate_boost = new_boost
            if not self._initializing:
                self._lang_rate_boosts[self._primary_lang] = new_boost
                set_value(f"rateBoost_{self._primary_lang}", new_boost)
            self._last_applied_rate_boost.clear()
            self._last_applied_rate.clear()

    def _get_pitch(self) -> int:
        return self._pitch

    def _set_pitch(self, value: int) -> None:
        with self._lock:
            self._pitch = self._clamp_percent(value)
            self._last_applied_pitch.clear()

    def _get_volume(self) -> int:
        return self._volume

    def _set_volume(self, value: int) -> None:
        new_vol = self._clamp_percent(value)
        with self._lock:
            if self._initializing:
                self._volume = new_vol
                self._last_applied_volume.clear()
                return
            delta = new_vol - self._volume
            self._volume = new_vol
            if delta != 0:
                for lang in self._enabled_langs:
                    updated = self._clamp_percent(self._lang_volumes.get(lang, 100) + delta)
                    self._lang_volumes[lang] = updated
                    set_value(f"volume_{lang}", updated)
            self._last_applied_volume.clear()
