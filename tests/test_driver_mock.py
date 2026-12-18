# tests/test_driver_mock.py
# Mocked integration tests for synthDrivers/tsm.py without requiring live NVDA.

from __future__ import annotations

from dataclasses import dataclass
import os
import sys
import types
import unittest

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "addon"))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)


class _FakeNotifier:
    def __init__(self):
        self._handlers = []

    def register(self, fn):
        if fn not in self._handlers:
            self._handlers.append(fn)

    def unregister(self, fn):
        if fn in self._handlers:
            self._handlers.remove(fn)

    def notify(self, **kwargs):
        for fn in list(self._handlers):
            fn(**kwargs)


class _FakeFilter:
    def __init__(self):
        self._handlers = []

    def register(self, fn):
        if fn not in self._handlers:
            self._handlers.append(fn)

    def unregister(self, fn):
        if fn in self._handlers:
            self._handlers.remove(fn)

    def apply(self, value, **kwargs):
        cur = value
        for fn in list(self._handlers):
            cur = fn(cur, **kwargs)
        return cur


@dataclass
class _IndexCommand:
    index: int


@dataclass
class _LangChangeCommand:
    lang: str | None


class _SettingStub:
    def __init__(self, setting_id: str):
        self.id = setting_id


class _BaseSynthDriver:
    supportedCommands = set()
    supportedSettings = ()

    @classmethod
    def VolumeSetting(cls):
        return _SettingStub("volume")

    @classmethod
    def RateSetting(cls):
        return _SettingStub("rate")

    @classmethod
    def RateBoostSetting(cls):
        return _SettingStub("rateBoost")

    @classmethod
    def PitchSetting(cls):
        return _SettingStub("pitch")

    def initSettings(self):
        # Simulate NVDA restoring saved [speech][self.name] values during initSettings.
        import config

        speech_conf = config.conf.get("speech", {})
        saved = speech_conf.get(getattr(self, "name", ""), {})
        for setting in getattr(self, "supportedSettings", ()):
            sid = getattr(setting, "id", None)
            if sid and sid in saved:
                setter = getattr(self, f"_set_{sid}", None)
                if setter is not None:
                    setter(saved[sid])

    def terminate(self):
        pass


class _MockUnderlyingSynth(_BaseSynthDriver):
    instances_created: dict[str, int] = {}

    def __init__(
        self,
        name: str,
        supports_lang_change: bool,
        default_voice: str,
        supported_setting_ids: tuple[str, ...] = ("rate", "volume"),
    ):
        self.name = name
        self.supportedCommands = (
            {_IndexCommand, _LangChangeCommand} if supports_lang_change else {_IndexCommand}
        )
        self.supportedSettings = tuple(_SettingStub(sid) for sid in supported_setting_ids)
        self.voice = default_voice
        self.rate = 50
        self.rateBoost = False
        self.pitch = 50
        self.volume = 100
        self.spoken: list[dict] = []
        self.cancelled = 0
        self.terminated = False
        _MockUnderlyingSynth.instances_created[name] = (
            _MockUnderlyingSynth.instances_created.get(name, 0) + 1
        )

    def speak(self, seq):
        self.spoken.append(
            {
                "voice": self.voice,
                "rate": self.rate,
                "rateBoost": self.rateBoost,
                "pitch": self.pitch,
                "volume": self.volume,
                "seq": list(seq),
            }
        )
        for item in seq:
            if isinstance(item, _IndexCommand):
                sys.modules["synthDriverHandler"].synthIndexReached.notify(
                    synth=self, index=item.index
                )
        sys.modules["synthDriverHandler"].synthDoneSpeaking.notify(synth=self)

    def cancel(self):
        self.cancelled += 1

    def terminate(self):
        self.terminated = True


def _install_fake_nvda_modules():
    # Minimal mock NVDA modules so synthDrivers/tsm.py can be imported and tested offline.
    conf_data = {
        "speech": {
            "tsm": {
                "rate": 100,
                "rateBoost": True,
                "pitch": 60,
                "volume": 100,
            }
        },
        "TSM": {
            "strategy": "sentence",
            "detectionMode": "auto",
            "defaultLatinLanguage": "en",
            "frenchLocale": "fr_CA",
            "respectMarkupLang": True,
            "contextCarryOver": True,
            "synth_ja": "sapi5",
            "synth_en": "oneCore",
            "synth_fr": "oneCore",
            "voice_ja": "",
            "voice_en": "",
            "voice_fr": "",
            "rate_ja": 50,
            "rate_en": 60,
            "rate_fr": 35,
            "rateBoost_ja": True,
            "rateBoost_en": False,
            "rateBoost_fr": False,
            "volume_ja": 100,
            "volume_en": 90,
            "volume_fr": 80,
        },
    }

    class _Conf(dict):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.spec = {}

    config_mod = types.ModuleType("config")
    config_mod.conf = _Conf(conf_data)

    log_mod = types.ModuleType("logHandler")

    class _Log:
        def debug(self, *a, **k): pass
        def info(self, *a, **k): pass
        def warning(self, *a, **k): pass
        def error(self, *a, **k): pass

    log_mod.log = _Log()

    speech_mod = types.ModuleType("speech")
    speech_cmds_mod = types.ModuleType("speech.commands")
    speech_cmds_mod.IndexCommand = _IndexCommand
    speech_cmds_mod.LangChangeCommand = _LangChangeCommand
    speech_ext_mod = types.ModuleType("speech.extensions")
    speech_ext_mod.filter_speechSequence = _FakeFilter()
    speech_mod.commands = speech_cmds_mod
    speech_mod.extensions = speech_ext_mod
    speech_mod.speech = types.SimpleNamespace(speak=lambda *a, **k: None)

    sdh_mod = types.ModuleType("synthDriverHandler")
    sdh_mod.SynthDriver = _BaseSynthDriver
    sdh_mod.synthDoneSpeaking = _FakeNotifier()
    sdh_mod.synthIndexReached = _FakeNotifier()
    sdh_mod._cur = None
    sdh_mod.getSynth = lambda: sdh_mod._cur
    sdh_mod.getSynthList = lambda: [
        ("sapi5", "Microsoft Speech API version 5"),
        ("oneCore", "Windows OneCore voices"),
        ("tsm", "Trilingual Speech Manager"),
    ]

    def _get_synth_driver(name):
        if name == "sapi5":
            return lambda: _MockUnderlyingSynth(
                "sapi5",
                supports_lang_change=False,
                default_voice="Haruka",
                supported_setting_ids=("rate", "pitch", "volume"),
            )
        if name == "oneCore":
            return lambda: _MockUnderlyingSynth(
                "oneCore",
                supports_lang_change=True,
                default_voice="Zira",
                supported_setting_ids=("rate", "rateBoost", "volume"),
            )
        raise KeyError(name)

    sdh_mod._getSynthDriver = _get_synth_driver

    sys.modules["config"] = config_mod
    sys.modules["logHandler"] = log_mod
    sys.modules["speech"] = speech_mod
    sys.modules["speech.commands"] = speech_cmds_mod
    sys.modules["speech.extensions"] = speech_ext_mod
    sys.modules["synthDriverHandler"] = sdh_mod
    return config_mod, speech_ext_mod, sdh_mod


class TestTSMDriver(unittest.TestCase):
    def setUp(self):
        _MockUnderlyingSynth.instances_created.clear()
        self.config_mod, self.speech_ext_mod, self.sdh_mod = _install_fake_nvda_modules()
        # Reload tsm module cleanly against mocks.
        sys.modules.pop("synthDrivers.tsm", None)
        import synthDrivers.tsm as tsm_mod

        self.tsm_mod = tsm_mod
        self.driver = tsm_mod.SynthDriver()
        self.sdh_mod._cur = self.driver

    def tearDown(self):
        self.driver.terminate()

    def test_shared_onecore_instance_pooling(self):
        # sapi5 (ja) and oneCore (shared by en & fr) should each be created exactly once.
        self.assertEqual(_MockUnderlyingSynth.instances_created.get("sapi5"), 1)
        self.assertEqual(_MockUnderlyingSynth.instances_created.get("oneCore"), 1)

    def test_trilingual_routing_offsets_and_lang_forwarding(self):
        reached_indexes = []
        done_events = []
        self.sdh_mod.synthIndexReached.register(
            lambda synth=None, index=None: reached_indexes.append((synth, index))
        )
        self.sdh_mod.synthDoneSpeaking.register(
            lambda synth=None: done_events.append(synth)
        )

        raw_seq = [
            _IndexCommand(10),
            "こんにちは、テストです。",
            _IndexCommand(20),
            "Dear students, please review your course schedule for the fall semester.",
            _IndexCommand(30),
            "Chers étudiants, veuillez consulter votre horaire de cours.",
        ]
        filtered = self.speech_ext_mod.filter_speechSequence.apply(raw_seq)
        self.driver.speak(filtered)
        self.driver._queue.join()

        sapi5 = self.driver._synth_pool["sapi5"]
        onecore = self.driver._synth_pool["oneCore"]

        self.assertEqual(len(sapi5.spoken), 1)
        self.assertEqual(sapi5.spoken[0]["rate"], 50)
        self.assertEqual(sapi5.spoken[0]["volume"], 100)
        self.assertIn("こんにちは、テストです。", sapi5.spoken[0]["seq"])

        self.assertEqual(len(onecore.spoken), 2)
        # English chunk: independent rate=60, volume=90, LangChangeCommand("en_US") forwarded
        self.assertEqual(onecore.spoken[0]["rate"], 60)
        self.assertEqual(onecore.spoken[0]["volume"], 90)
        self.assertEqual(onecore.spoken[0]["seq"][0], _LangChangeCommand("en_US"))
        # French chunk: independent rate=35, volume=80, LangChangeCommand("fr_CA")
        self.assertEqual(onecore.spoken[1]["rate"], 35)
        self.assertEqual(onecore.spoken[1]["volume"], 80)
        self.assertEqual(onecore.spoken[1]["seq"][0], _LangChangeCommand("fr_CA"))

        # Indexes and done notifications relayed as TSM
        tsm_indexes = [idx for s, idx in reached_indexes if s is self.driver]
        self.assertEqual(tsm_indexes, [10, 20, 30])
        self.assertIn(self.driver, done_events)

    def test_settings_ring_standard_items_and_linked_rate_volume(self):
        setting_ids = [s.id for s in self.driver.supportedSettings]
        self.assertEqual(setting_ids, ["rate", "rateBoost", "pitch", "volume"])

        # initSettings should restore pitch without clobbering [TSM] per-language rates/rateBoosts.
        self.driver.initSettings()
        self.assertEqual(self.driver._get_rate(), 50)
        self.assertEqual(self.driver._get_volume(), 100)
        self.assertTrue(self.driver._get_rateBoost())
        self.assertEqual(self.driver._get_pitch(), 60)
        self.assertEqual(self.config_mod.conf["TSM"]["rate_ja"], 50)
        self.assertEqual(self.config_mod.conf["TSM"]["rate_en"], 60)
        self.assertEqual(self.config_mod.conf["TSM"]["rate_fr"], 35)
        self.assertTrue(self.config_mod.conf["TSM"]["rateBoost_ja"])
        self.assertFalse(self.config_mod.conf["TSM"]["rateBoost_en"])
        self.assertFalse(self.config_mod.conf["TSM"]["rateBoost_fr"])

        # Increasing rate in Settings Ring by +10 shifts all 3 languages by +10.
        self.driver._set_rate(60)
        self.assertEqual(self.config_mod.conf["TSM"]["rate_ja"], 60)
        self.assertEqual(self.config_mod.conf["TSM"]["rate_en"], 70)
        self.assertEqual(self.config_mod.conf["TSM"]["rate_fr"], 45)

        # Decreasing volume in Settings Ring by -15 shifts all 3 languages by -15.
        self.driver._set_volume(85)
        self.assertEqual(self.config_mod.conf["TSM"]["volume_ja"], 85)
        self.assertEqual(self.config_mod.conf["TSM"]["volume_en"], 75)
        self.assertEqual(self.config_mod.conf["TSM"]["volume_fr"], 65)

        # Speak across all 3 languages and verify rateBoost/pitch/rate/volume dispatch.
        seq = [
            _LangChangeCommand("ja_JP"),
            "日本語です。",
            _LangChangeCommand("en_US"),
            "English text.",
            _LangChangeCommand("fr_CA"),
            "Texte français.",
        ]
        self.driver.speak(seq)
        self.driver._queue.join()

        sapi5 = self.driver._synth_pool["sapi5"]
        onecore = self.driver._synth_pool["oneCore"]

        # sapi5 supports rate, pitch, volume (NOT rateBoost)
        self.assertEqual(sapi5.spoken[-1]["rate"], 60)
        self.assertEqual(sapi5.spoken[-1]["pitch"], 60)
        self.assertEqual(sapi5.spoken[-1]["volume"], 85)
        self.assertFalse(sapi5.spoken[-1]["rateBoost"])

        # oneCore supports rate, rateBoost, volume (NOT pitch); en/fr have rateBoost=False
        self.assertEqual(onecore.spoken[-2]["rate"], 70)
        self.assertEqual(onecore.spoken[-2]["volume"], 75)
        self.assertFalse(onecore.spoken[-2]["rateBoost"])
        self.assertEqual(onecore.spoken[-2]["pitch"], 50)
        self.assertEqual(onecore.spoken[-1]["rate"], 45)
        self.assertEqual(onecore.spoken[-1]["volume"], 65)
        self.assertFalse(onecore.spoken[-1]["rateBoost"])

    def test_per_language_rate_boost_on_shared_onecore(self):
        # Japanese and English share oneCore; Japanese has rateBoost=True, English has False.
        self.config_mod.conf["TSM"]["synth_ja"] = "oneCore"
        self.config_mod.conf["TSM"]["synth_en"] = "oneCore"
        self.config_mod.conf["TSM"]["synth_fr"] = "oneCore"
        self.config_mod.conf["TSM"]["rateBoost_ja"] = True
        self.config_mod.conf["TSM"]["rateBoost_en"] = False
        self.config_mod.conf["TSM"]["rateBoost_fr"] = True
        self.driver.terminate()
        self.driver = self.tsm_mod.SynthDriver()
        self.sdh_mod._cur = self.driver

        seq = [
            _LangChangeCommand("ja_JP"),
            "日本語の高速読み上げです。",
            _LangChangeCommand("en_US"),
            "English at normal speed.",
            _LangChangeCommand("fr_CA"),
            "Français rapide.",
        ]
        self.driver.speak(seq)
        self.driver._queue.join()

        onecore = self.driver._synth_pool["oneCore"]
        self.assertEqual(len(onecore.spoken), 3)
        self.assertTrue(onecore.spoken[0]["rateBoost"])
        self.assertFalse(onecore.spoken[1]["rateBoost"])
        self.assertTrue(onecore.spoken[2]["rateBoost"])

        # Toggling rateBoost via Settings Ring updates Japanese only and keeps en/fr intact.
        self.driver._set_rateBoost(False)
        self.assertFalse(self.config_mod.conf["TSM"]["rateBoost_ja"])
        self.assertFalse(self.config_mod.conf["TSM"]["rateBoost_en"])
        self.assertTrue(self.config_mod.conf["TSM"]["rateBoost_fr"])

    def test_explicit_voice_override_skips_lang_command_and_restores_default(self):
        self.config_mod.conf["TSM"]["voice_fr"] = "Caroline_CA"
        self.config_mod.conf["TSM"]["voice_en"] = ""

        seq = [
            _LangChangeCommand("fr_CA"),
            "Bonjour tout le monde!",
            _LangChangeCommand("en_US"),
            "Hello everyone, welcome!",
        ]
        self.driver.speak(seq)
        self.driver._queue.join()

        onecore = self.driver._synth_pool["oneCore"]
        self.assertEqual(len(onecore.spoken), 2)
        # French used explicit voice override and did NOT prepend LangChangeCommand.
        self.assertEqual(onecore.spoken[0]["voice"], "Caroline_CA")
        self.assertFalse(any(isinstance(x, _LangChangeCommand) for x in onecore.spoken[0]["seq"]))
        # English restored default voice ("Zira") and prepended LangChangeCommand("en_US").
        self.assertEqual(onecore.spoken[1]["voice"], "Zira")
        self.assertEqual(onecore.spoken[1]["seq"][0], _LangChangeCommand("en_US"))

    def test_index_only_chunk_does_not_deadlock(self):
        reached = []
        self.sdh_mod.synthIndexReached.register(
            lambda synth=None, index=None: reached.append((synth, index))
        )
        self.driver.speak([_IndexCommand(99)])
        self.driver._queue.join()
        self.assertIn((self.driver, 99), reached)

    def test_empty_config_keys_do_not_raise_keyerror(self):
        # Fresh empty config starts cleanly with the primary language only (no KeyError).
        self.config_mod.conf["TSM"].clear()
        self.driver.terminate()
        self.driver = self.tsm_mod.SynthDriver()
        self.assertEqual(len(self.driver._enabled_langs), 1)
        primary = self.driver._primary_lang
        self.assertIn(primary, self.driver._lang_synth_name)

    def test_legacy_01x_config_migrates_to_trilingual(self):
        # Upgraded 0.1.x config with synth_en/synth_fr but no enabledLanguages auto-enables ja/en/fr.
        self.config_mod.conf["TSM"].clear()
        self.config_mod.conf["TSM"]["synth_ja"] = "oneCore"
        self.config_mod.conf["TSM"]["synth_en"] = "oneCore"
        self.config_mod.conf["TSM"]["synth_fr"] = "oneCore"
        self.driver.terminate()
        self.driver = self.tsm_mod.SynthDriver()
        self.assertEqual(self.driver._enabled_langs, ["ja", "en", "fr"])

    def test_max_ten_languages_and_test_sample_preview(self):
        from synthDrivers._tsmCore.config_spec import save_enabled_languages

        twelve = ["ja", "en", "fr", "es", "de", "it", "pt", "zh", "ko", "ru", "ar", "el"]
        saved = save_enabled_languages(twelve, primary_lang="ja")
        self.assertEqual(len(saved), 10)
        self.assertEqual(saved[0], "ja")

        self.driver.terminate()
        self.driver = self.tsm_mod.SynthDriver()
        self.sdh_mod._cur = self.driver
        self.assertEqual(len(self.driver._enabled_langs), 10)
        self.assertIn("ko", self.driver._lang_synth_name)
        self.assertIn("ru", self.driver._lang_synth_name)

        handled = self.driver.speak_test_sample(
            lang="fr",
            synth_name="oneCore",
            voice="Caroline_CA",
            rate=42,
            rate_boost=False,
            volume=88,
            locale_tag="fr_CA",
            text="Bonjour test.",
        )
        self.assertTrue(handled)
        self.driver._queue.join()
        onecore = self.driver._synth_pool["oneCore"]
        self.assertEqual(onecore.spoken[-1]["voice"], "Caroline_CA")
        self.assertEqual(onecore.spoken[-1]["rate"], 42)
        self.assertEqual(onecore.spoken[-1]["volume"], 88)
        self.assertFalse(onecore.spoken[-1]["rateBoost"])

    def test_available_languages_and_voices_never_raise_not_implemented(self):
        # Regression test for NVDA speech.languageHandling calling availableLanguages/availableVoices.
        langs = self.driver._get_availableLanguages()
        self.assertIn("ja", langs)
        self.assertIn("ja_JP", langs)
        self.assertIn("en", langs)
        self.assertIn("en_US", langs)
        self.assertIn("fr", langs)
        self.assertIn("fr_CA", langs)
        self.assertNotIn("ru", langs)

        voices = self.driver._getAvailableVoices()
        self.assertIn("ja", voices)
        self.assertIn("en", voices)
        self.assertIn("fr", voices)


if __name__ == "__main__":
    unittest.main(verbosity=2)
