# synthDrivers/_tsmCore/i18n.py
# Lightweight built-in Japanese/English localization helper for TSM.

from __future__ import annotations

try:
    import languageHandler
except ImportError:
    languageHandler = None


_JA_MESSAGES: dict[str, str] = {
    "Trilingual Speech Manager": "Trilingual Speech Manager",
    "Trilingual Speech Manager (TSM)": "Trilingual Speech Manager (TSM)",
    "Trilingual Speech Manager...": "Trilingual Speech Manager...",
    "Trilingual Speech Manager Settings": "Trilingual Speech Manager 設定",
    "Trilingual Speech Manager Help": "Trilingual Speech Manager ヘルプ",
    "Opens Trilingual Speech Manager settings.": "Trilingual Speech Manager の設定を開きます。",
    "Opens Trilingual Speech Manager help documentation.": "Trilingual Speech Manager のヘルプを開きます。",
    "General": "全般",
    "&Categories:": "カテゴリ(&C):",
    "&Primary language:": "主言語(&P):",
    "Primary": "主言語",
    "{name} (Primary)": "{name}（主言語）",
    "Add &language:": "追加する言語(&L):",
    "Add la&nguage": "言語を追加(&N)",
    "Re&move this language": "この言語を削除(&M)",
    "Maximum of {max} languages reached.": "追加できる言語は最大 {max} 言語までです。",
    "No additional languages available to add.": "追加できる言語はもうありません。",
    "Added language: {name}": "言語を追加しました: {name}",
    "Removed language: {name}": "言語を削除しました: {name}",
    "Cannot remove the primary language.": "主言語は削除できません。",
    "Script / Latin switching strategy:": "文字体系とラテン文字の切り替え方式:",
    "Sentence (recommended)": "文章単位（推奨）",
    "Word": "単語単位",
    "Latin language detection mode:": "ラテン文字の言語判定モード:",
    "Auto detect": "自動判定",
    "Force {name}": "{name} に固定",
    "Fallback Latin language for short or ambiguous text:": "短い語・曖昧なテキストの既定ラテン言語:",
    "Respect explicit markup language tags (e.g. HTML lang attribute)": "HTML などの明示的な言語属性 (lang) を優先する",
    "Keep previous language context within the same utterance": "同じ読み上げ内で直前の言語文脈を引き継ぐ",
    "&Synthesizer:": "音声エンジン(&S):",
    "&Voice:": "ボイス(&V):",
    "&Locale (for automatic voice switching):": "地域コード（自動ボイス切替用）(&L):",
    "&Rate (0 to 100):": "速さ (0〜100)(&R):",
    "Rate &boost": "高速読み上げ(&B)",
    "V&olume (0 to 100):": "音量 (0〜100)(&O):",
    "&Test voice": "テスト発声(&T)",
    "Auto (engine default / LangChange)": "自動（エンジンの既定 / 自動言語切替）",
    "(Auto select)": "（自動選択）",
    "OK": "OK",
    "Cancel": "キャンセル",
    "&Apply": "適用(&A)",
    "Cycles the Latin language detection mode across enabled Latin languages.": "有効なラテン文字言語の間で判定モードを切り替えます（自動判定・各言語固定）。",
    "TSM detection mode: Auto": "TSM 判定モード: 自動判定",
    "TSM detection mode: Force {name}": "TSM 判定モード: {name} に固定",
    "No Latin languages are currently enabled.": "現在有効なラテン文字言語がありません。",
    "Failed to reload Trilingual Speech Manager: {error}": "Trilingual Speech Manager の再読み込みに失敗しました: {error}",
    "Could not open Trilingual Speech Manager help file.": "Trilingual Speech Manager のヘルプファイルを開けませんでした。",
    "Failed to test voice: {error}": "テスト発声に失敗しました: {error}",
}


def is_japanese_ui() -> bool:
    if languageHandler is None:
        return False
    try:
        lang = languageHandler.getLanguage() or ""
    except Exception:
        return False
    return lang.lower().startswith("ja")


def translate(text: str) -> str:
    if is_japanese_ui():
        return _JA_MESSAGES.get(text, text)
    return text
