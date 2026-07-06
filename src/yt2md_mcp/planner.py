"""Subtitle language priority planner.

Port of SubsPlanner.swift from yt-kb-app. Builds an ordered, deduplicated
list of (lang_key, is_auto) attempts from the video metadata and a priority
list of tokens:

  "@original" — the video's original audio language
  "@english"  — English fallback
  "@any"      — first alphabetical key in auto, then manual tracks

Any other token is treated as a raw BCP-47 language code ("ru", "fr-FR").
For each requested language both auto and manual tracks are tried, auto first
(auto-captions are the common case; manual tracks on YouTube are often
community translations of unknown quality).
"""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_PRIORITY = ["@original", "@english", "@any"]

# YouTube includes pseudo-tracks like "live_chat" (chat replay JSON) in the
# subtitles dict. Those aren't transcripts and always fail downstream.
NON_TRANSCRIPT_KEYS = {"live_chat", "rechat"}


@dataclass(frozen=True)
class Attempt:
    lang_key: str
    is_auto: bool


def _base(code: str) -> str:
    return code.split("-", 1)[0].lower()


def pick_lang(desired: str | None, tracks: dict | None) -> str | None:
    """Pick a track key matching `desired`: exact match, then base-prefix
    match (so "en" matches "en-US" and vice versa)."""
    if not desired or not tracks:
        return None
    if desired in tracks:
        return desired
    base = _base(desired)
    for key in tracks:
        if _base(key) == base:
            return key
    return None


def build_plan(
    auto: dict | None,
    manual: dict | None,
    original_language: str | None,
    priority: list[str] | None = None,
) -> list[Attempt]:
    auto = {k: v for k, v in (auto or {}).items() if k not in NON_TRANSCRIPT_KEYS}
    manual = {k: v for k, v in (manual or {}).items() if k not in NON_TRANSCRIPT_KEYS}

    attempts: list[Attempt] = []
    seen: set[tuple[str, bool]] = set()

    def add(key: str | None, is_auto: bool) -> None:
        if not key or (key, is_auto) in seen:
            return
        seen.add((key, is_auto))
        attempts.append(Attempt(key, is_auto))

    for token in priority or DEFAULT_PRIORITY:
        if token == "@original":
            add(pick_lang(original_language, auto), True)
            add(pick_lang(original_language, manual), False)
        elif token == "@english":
            add(pick_lang("en", auto), True)
            add(pick_lang("en", manual), False)
        elif token == "@any":
            if auto:
                add(sorted(auto)[0], True)
            if manual:
                add(sorted(manual)[0], False)
        else:
            add(pick_lang(token, auto), True)
            add(pick_lang(token, manual), False)

    return attempts


def is_fallback(lang_key: str, original_language: str | None) -> bool:
    """True when the picked track's language differs from the video's
    original language (compared by base code, "en-US" == "en")."""
    if not original_language:
        return False
    return _base(lang_key) != _base(original_language)
