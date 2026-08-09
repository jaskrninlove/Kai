from __future__ import annotations

from kai.core.locals import raw, t
from kai.utils.premium import render


def render_help_page(page: int) -> tuple[str, int]:
    pages = raw("help.pages")
    total = len(pages)
    page = max(1, min(page, total))
    data = pages[page - 1]

    lines = "\n".join(f":dot2: <code>{cmd}</code> — {desc}" for cmd, desc in data["items"])
    header = t("help.header")

    text = render(
        f"<b>{header}</b>  {data['icon']} {page}/{total}\n\n"
        f"<b>{data['icon']} {data['title']}</b>\n\n"
        f"<blockquote>{lines}</blockquote>\n\n"
        f"<i>{data['footer']}</i>"
    )
    return text, total