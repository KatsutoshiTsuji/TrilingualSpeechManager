# tests/test_lang_detector.py
# Unit tests for Trilingual Speech Manager (TSM) language detector and driver routing.

from __future__ import annotations

from dataclasses import dataclass
import os
import sys
import unittest

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "addon"))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from synthDrivers._tsmCore.lang_detector import (
    DetectionOptions,
    LANG_EN,
    LANG_FR,
    LANG_JA,
    detect_latin_language,
    transform_speech_sequence,
)


@dataclass(frozen=True)
class FakeLangCmd:
    lang: str | None


@dataclass(frozen=True)
class FakeIndexCmd:
    index: int


class TestLatinDetector(unittest.TestCase):
    def test_quebec_university_french_sentences(self):
        samples = [
            "Bonjour, veuillez consulter votre horaire de cours pour la session d'automne.",
            "Chers étudiants, l'inscription aux cours est maintenant ouverte sur le portail.",
            "C'est un rappel important concernant votre demande à l'Université de Montréal.",
            "Merci beaucoup pour votre message. Nous vous répondrons dans les plus brefs délais.",
            "Le français suit ci-dessous.",
            "Il est grand et nous allons au campus demain.",  # No accents at all!
            "Bonjour à tous!",
        ]
        for text in samples:
            with self.subTest(text=text):
                self.assertEqual(detect_latin_language(text), LANG_FR)

    def test_english_sentences_and_loanwords(self):
        samples = [
            "Dear students, please review your course schedule for the fall semester.",
            "Welcome to the university portal. Click the link below to complete registration.",
            "I went to a small café yesterday to update my résumé for the interview.",
            "This is an important notice regarding your upcoming classes and deadlines.",
            "We don't have classes on Monday because of the holiday.",
            "Thank you for your email. We will get back to you soon.",
        ]
        for text in samples:
            with self.subTest(text=text):
                self.assertEqual(detect_latin_language(text), LANG_EN)

    def test_short_ambiguous_ui_words_do_not_false_trigger_french(self):
        # Short UI strings should return EN or None (never FR).
        for ui_text in ("File", "Menu", "Table", "Page", "OK", "Information", "Settings", "Button"):
            with self.subTest(ui_text=ui_text):
                self.assertNotEqual(detect_latin_language(ui_text), LANG_FR)

    def test_forced_modes(self):
        self.assertEqual(
            detect_latin_language("Bonjour tout le monde", mode=LANG_EN),
            LANG_EN,
        )
        self.assertEqual(
            detect_latin_language("Hello everyone, how are you?", mode=LANG_FR),
            LANG_FR,
        )


class TestSequenceTransform(unittest.TestCase):
    def _extract_lang_text_pairs(self, seq):
        out = []
        cur = None
        for item in seq:
            if isinstance(item, FakeLangCmd):
                cur = item.lang
            elif isinstance(item, str) and item.strip():
                out.append((cur, item))
        return out

    def test_bilingual_quebec_email_multiline(self):
        email_text = (
            "Dear students, please review the attached schedule for the fall term.\n"
            "Chers étudiants, veuillez consulter l'horaire ci-joint pour la session d'automne."
        )
        opts = DetectionOptions(french_locale="fr_CA")
        res = transform_speech_sequence(
            [email_text],
            options=opts,
            lang_command_cls=FakeLangCmd,
            index_command_cls=FakeIndexCmd,
        )
        pairs = self._extract_lang_text_pairs(res)
        self.assertEqual(len(pairs), 2)
        self.assertEqual(pairs[0][0], "en_US")
        self.assertIn("Dear students", pairs[0][1])
        self.assertEqual(pairs[1][0], "fr_CA")
        self.assertIn("Chers étudiants", pairs[1][1])

    def test_bilingual_subject_with_slash(self):
        subject = "Course Registration / Inscription aux cours"
        opts = DetectionOptions(french_locale="fr_CA")
        res = transform_speech_sequence(
            [subject],
            options=opts,
            lang_command_cls=FakeLangCmd,
            index_command_cls=FakeIndexCmd,
        )
        pairs = self._extract_lang_text_pairs(res)
        self.assertEqual(len(pairs), 2)
        self.assertEqual(pairs[0][0], "en_US")
        self.assertEqual(pairs[1][0], "fr_CA")

    def test_french_paragraph_inside_html_lang_en_container(self):
        # Very common on Canadian bilingual portals: <html lang="en"> wraps French text.
        seq = [
            FakeLangCmd("en_CA"),
            "Bonjour, veuillez consulter votre horaire de cours sur le portail étudiant.",
        ]
        opts = DetectionOptions(french_locale="fr_CA", respect_markup_lang=True)
        res = transform_speech_sequence(
            seq,
            options=opts,
            lang_command_cls=FakeLangCmd,
            index_command_cls=FakeIndexCmd,
        )
        pairs = self._extract_lang_text_pairs(res)
        self.assertEqual(pairs[0][0], "fr_CA")

    def test_explicit_html_lang_fr_respected_even_for_ambiguous_word(self):
        seq = [FakeLangCmd("fr_FR"), "Table"]
        opts = DetectionOptions(french_locale="fr_CA", respect_markup_lang=True)
        res = transform_speech_sequence(
            seq,
            options=opts,
            lang_command_cls=FakeLangCmd,
            index_command_cls=FakeIndexCmd,
        )
        pairs = self._extract_lang_text_pairs(res)
        self.assertEqual(pairs[0], ("fr_FR", "Table"))

    def test_japanese_inside_french_page_still_switches_to_japanese(self):
        seq = [FakeLangCmd("fr_CA"), "ケベック州への引っ越し準備をしています。"]
        opts = DetectionOptions(french_locale="fr_CA", respect_markup_lang=True)
        res = transform_speech_sequence(
            seq,
            options=opts,
            lang_command_cls=FakeLangCmd,
            index_command_cls=FakeIndexCmd,
        )
        pairs = self._extract_lang_text_pairs(res)
        self.assertEqual(pairs[0][0], "ja_JP")

    def test_trilingual_sequence_with_indexes(self):
        seq = [
            FakeIndexCmd(1),
            "次のメールを確認してください。",
            FakeIndexCmd(2),
            "Welcome to Montreal! Please check your student account.",
            FakeIndexCmd(3),
            "Bienvenue à Montréal! Veuillez vérifier votre compte étudiant.",
            FakeIndexCmd(4),
            FakeIndexCmd(5),  # consecutive index should collapse to last
        ]
        opts = DetectionOptions(french_locale="fr_CA")
        res = transform_speech_sequence(
            seq,
            options=opts,
            lang_command_cls=FakeLangCmd,
            index_command_cls=FakeIndexCmd,
        )
        pairs = self._extract_lang_text_pairs(res)
        self.assertEqual([lang for lang, _ in pairs], ["ja_JP", "en_US", "fr_CA"])
        indexes = [item.index for item in res if isinstance(item, FakeIndexCmd)]
        self.assertEqual(indexes, [1, 2, 3, 5])

    def test_word_mode_splits_japanese_and_french(self):
        seq = ["案内: Veuillez consulter votre horaire です。"]
        opts = DetectionOptions(strategy="word", french_locale="fr_CA")
        res = transform_speech_sequence(
            seq,
            options=opts,
            lang_command_cls=FakeLangCmd,
            index_command_cls=FakeIndexCmd,
        )
        pairs = self._extract_lang_text_pairs(res)
        self.assertEqual([lang for lang, _ in pairs], ["ja_JP", "fr_CA", "ja_JP"])

    def test_two_language_ja_en_never_misclassifies_as_french(self):
        opts = DetectionOptions(
            strategy="sentence",
            detection_mode="auto",
            enabled_languages=("ja", "en"),
            primary_lang="ja",
        )
        seq = [
            "日本語の文章です。",
            "Bonjour tout le monde, merci beaucoup.",
        ]
        res = transform_speech_sequence(
            seq,
            options=opts,
            lang_command_cls=FakeLangCmd,
            index_command_cls=FakeIndexCmd,
        )
        pairs = self._extract_lang_text_pairs(res)
        self.assertEqual([lang for lang, _ in pairs], ["ja_JP", "en_US"])

    def test_multilingual_script_and_extra_latin_detection(self):
        opts = DetectionOptions(
            strategy="sentence",
            detection_mode="auto",
            enabled_languages=("ja", "en", "fr", "es", "de", "ko", "ru"),
            primary_lang="ja",
        )
        seq = [
            "こんにちは、多言語テストです。",
            "안녕하세요. 한국어 음성 테스트입니다.",
            "Привет. Это тест чтения на русском языке.",
            "Hola, gracias por su mensaje en español.",
            "Hallo, dies ist ein Sprachtest auf Deutsch.",
        ]
        res = transform_speech_sequence(
            seq,
            options=opts,
            lang_command_cls=FakeLangCmd,
            index_command_cls=FakeIndexCmd,
        )
        pairs = self._extract_lang_text_pairs(res)
        self.assertEqual(
            [lang for lang, _ in pairs],
            ["ja_JP", "ko_KR", "ru_RU", "es_ES", "de_DE"],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
