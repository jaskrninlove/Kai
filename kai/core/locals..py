"""
Kai Bot - Locale Loader

Loads kai/locals/en.yml once at import time and exposes L (the raw dict)
plus t() for formatted, emoji-rendered string lookups.

Usage:
    from kai.core.locals import t

    text = t("start.welcome", name="Riya")
    title = t("help.pages.0.title")
"""

from __future__ import annotations

from pathlib import Path
from functools import reduce

import yaml

from kai.utils.premium import render

_LOCALE_PATH = Path(__file__).resolve().parent.parent / "locals" / "en.yml"

with open(_LOCALE_PATH, "r", encoding="utf-8") as f:
    L: dict = yaml.safe_load(f)


def _lookup(dotted_key: str):
    """kai: 'help.pages.0.title' -> L['help']['pages'][0]['title']"""
    parts = dotted_key.split(".")

    def step(node, part):
        if isinstance(node, list):
            return node[int(part)]
        return node[part]

    return reduce(step, parts, L)


def t(dotted_key: str, **kwargs) -> str:
    """Fetch a string by dotted key, .format(**kwargs) it, then render
    :emoji: tokens through the premium emoji engine."""
    value = _lookup(dotted_key)
    if kwargs:
        value = value.format(**kwargs)
    return render(value)


def raw(dotted_key: str):
    """Fetch raw (non-string) data, e.g. a list of command rows, unrendered."""
    return _lookup(dotted_key)