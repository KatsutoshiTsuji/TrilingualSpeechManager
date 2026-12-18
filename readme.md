# Trilingual Speech Manager (TSM)

* Author: Katsutoshi Tsuji (<k.tsuzi@gmail.com>)
* NVDA compatibility: 2026.1 to 2027.1
* License: GNU General Public License v2.0

## Overview

Trilingual Speech Manager (TSM) is an NVDA synthesizer add-on for seamless automatic multilingual speech switching. While designed with Japanese, English, and French workflows in mind, you can configure up to 10 active languages—each with its own synthesizer, voice, locale, rate, rate boost, and volume.

When web pages or documents provide explicit markup language tags (such as HTML `lang` attributes), TSM honors them directly. For untagged plain text, emails, code editors, and bilingual portals, TSM combines Unicode script detection with lightweight offline Latin-script detection (English, French, Spanish, German, Italian, Portuguese, and more).

## Key Features

* **NVDA-style multi-category settings dialog:** Accessible from **NVDA Menu -> Preferences -> Trilingual Speech Manager...**, featuring a category list on the left and clean settings panels on the right. Fresh installations start simply with your primary language and expand as you add more languages (up to 10).
* **Shared synthesizer pooling and cross-engine mixing:** Use Windows OneCore across multiple languages for ultra-smooth transitions within a single pooled driver instance, or mix different synthesizers such as OneCore, SAPI5, and eSpeak.
* **Independent per-language rate, rate boost, and volume:** Configure 0–100 rate, 0–100 volume, and a dedicated Rate Boost checkbox for each language. For example, you can keep Rate Boost enabled for your native language while leaving it off for second or third languages to reduce listening fatigue.
* **Built-in Test Voice button:** Preview any language's sample sentence right inside the settings dialog before saving (shortcut: `Alt+T`).
* **Synth Settings Ring synchronization:** Standard NVDA Synth Settings Ring controls (Rate, Rate Boost, Pitch, Volume) apply immediately while keeping per-language relative balances intact.
* **Modern NVDA integration:** Uses NVDA's official `speech.extensions.filter_speechSequence` hook so add-ons like Speech History continue working cleanly.

## Initial Setup

1. Install the add-on and restart NVDA.
2. If you plan to use Windows OneCore voices for additional languages (such as English or Canadian French), install the corresponding speech packages in Windows Settings -> Time & language -> Language & region (or Speech).
3. Open **NVDA Menu -> Preferences -> Trilingual Speech Manager...**.
4. Select your primary language in the left category list and configure its synthesizer, voice, rate, rate boost, and volume.
5. Add any extra languages you need (see below).
6. Press **OK** or **Apply**, then open NVDA Speech Settings (`NVDA+Ctrl+S`) and select **Trilingual Speech Manager** as your synthesizer.
7. Enable **Automatic language switching (when supported)** in NVDA's Speech settings so HTML language tags are forwarded to TSM.

## Adding and Removing Languages (Up to 10 Languages)

### Adding a Language

1. Open **NVDA Menu -> Preferences -> Trilingual Speech Manager...**.
2. With **General** selected in the left category list, press `Tab` to move into the settings pane.
3. Choose a language from the **Add language** dropdown (for example English, French, Spanish, German, Chinese, Korean, etc.).
4. Press the **Add language** button. A new category for that language is added to the left list and selected automatically.
5. Press `Tab` into the new language panel to select its synthesizer, voice, locale, rate, rate boost, and volume.
6. Use the **Test voice** button (shortcut: `Alt+T`) to listen to a sample sentence immediately—even before saving.
7. Press **OK** to save and activate your updated language configuration.

Tip: Only enabled languages participate in automatic text detection. Keeping your list limited to the languages you actually read (for example 2 languages for Japanese/English, or 3 languages for Japanese/English/French) maximizes detection accuracy.

### Removing a Language

1. Select the additional language you want to remove in the left category list (the primary language cannot be removed).
2. Press `Tab` to the **Remove this language** button and activate it.
3. Press **OK** to save, or **Cancel** to discard your changes.

## Using the NVDA Synth Settings Ring

While TSM is active, NVDA's Synth Settings Ring (Desktop: `NVDA+Ctrl+Left/Right Arrow`, Laptop: `NVDA+Ctrl+Shift+Left/Right Arrow`) provides four standard controls:

* **Rate:** Shifts all enabled languages together by the same amount, preserving your per-language speed differences.
* **Rate boost:** Toggles rate boost for your primary language without overwriting your independent checkboxes on additional languages.
* **Pitch:** Applied to underlying synthesizers that support pitch adjustment (such as SAPI5 or eSpeak).
* **Volume:** Shifts all enabled languages together by the same amount.

## Help Menu and Input Gestures

* **Help menu:** Open **NVDA Menu -> Help -> Trilingual Speech Manager Help** at any time to view this guide (automatically opens the Japanese or English version matching your NVDA interface language).
* **Input gestures:** Assign custom shortcuts in NVDA Menu -> Preferences -> Input Gestures -> **Trilingual Speech Manager** for:
    * Cycling the Latin language detection mode across enabled Latin languages (Auto / Force language)
    * Opening Trilingual Speech Manager settings
    * Opening Trilingual Speech Manager help documentation

## Tips

* **Smoothest transitions:** Assigning Windows OneCore across your languages keeps all switching inside a single pooled driver instance for near-zero transition latency.
* **Mixing synthesizers:** Different engines (OneCore, SAPI5, eSpeak) use different rate and loudness curves. Use each language's **Test voice** button (`Alt+T`) to balance speed and volume comfortably.
