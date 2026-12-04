from __future__ import annotations

import re

_AI_TELL = re.compile(
    r"(?<![\w-])(?:footguns?|load-bearing|delv(?:e|es|ed|ing)|seamless(?:ly)?|tapestr(?:y|ies)|testaments?"
    r"|realms?|pivotal|meticulous(?:ly)?|leverag(?:es|ed|ing)"
    r"|elevat(?:e|es|ed|ing)(?!\s+(?:privileges?|permissions?|access|rights|shells?|prompts?|process(?:es)?|tokens?))"
    r"|leverage(?=\s+(?:the|a|an|our|your|this|that|these|those|its|their|existing|it|them)\b))(?![\w-])",
    re.IGNORECASE,
)


def find_ai_tells(text: str) -> list[str]:
    """Find AI-tell words in prose, skipping ordinary technical senses such as `unlock` or the noun `leverage`.

    Args:
        text: The prose to scan.

    Returns:
        Each AI-tell word found, as written in the text.
    """
    return _AI_TELL.findall(text)


def ai_tell_message(tells: list[str]) -> str:
    """Name the AI-tell words found and say to replace them.

    Args:
        tells: The AI-tell words found.

    Returns:
        A message listing each distinct word once, in order of appearance.
    """
    words = ", ".join(dict.fromkeys(tells))
    return f"AI-tell word(s): {words}. These words read as machine-written. MUST use plain words instead."
