from __future__ import annotations

from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Markup

from kai.core.config import settings
from kai.core.locals import t
from kai.utils.premium import PREMIUM

# ─────────────────────────────────────────────────────────────────────────
# style="primary"/"success"/"danger" + icon_custom_emoji_id via api_kwargs.
# Owner / Support / Updates are URL buttons — they open the link directly,
# no callback / no in-bot panel.
# ─────────────────────────────────────────────────────────────────────────

BUTTON_ICONS = {
    "add": "5258362837411045098",
    "help": "5454371323595744068",
    "feature": "5258024802010026053",
    "support": "5172893417717367746",
    "updates": "4904936030232117798",
    "owner": "4904565554943099861",
    "back": "6039539366177541657",
    "next": "5884123981706956210",
    "home": "5873147866364514353",
    "about": "5999041732996504081",
    "safety": "5433892975362995314",
    "memory": "5280774071250872500",
    "mood": "6116183899388253363",
    "reset": "5256110612395605858",
    "getting_started": "5334705202492630985",
}


def icon(name: str) -> str | None:
    return BUTTON_ICONS.get(name) or PREMIUM.get(name)


def pbtn(
    text: str,
    *,
    callback_data: str | None = None,
    url: str | None = None,
    style: str | None = None,
    icon_key: str | None = None,
) -> Btn:
    api_kwargs = {}
    if style:
        api_kwargs["style"] = style
    if icon_key:
        emoji_id = icon(icon_key)
        if emoji_id:
            api_kwargs["icon_custom_emoji_id"] = emoji_id

    return Btn(
        text=text,
        callback_data=callback_data,
        url=url,
        api_kwargs=api_kwargs or None,
    )


# ── Main Menu ────────────────────────────────────────────────────────────

def main_menu() -> Markup:
    add_url = f"https://t.me/{settings.bot_username}?startgroup=true"

    return Markup([
        [pbtn(t("buttons.add_me"), url=add_url, style="success", icon_key="add")],
        [pbtn(t("buttons.help"), callback_data="help_1", style="primary", icon_key="help")],
        [pbtn(t("buttons.support"), url=settings.support_link, style="primary", icon_key="support"),
         pbtn(t("buttons.updates"), url=settings.updates_channel, style="primary", icon_key="updates")],
        [pbtn(t("buttons.owner"), url=f"https://t.me/{settings.owner_username}", style="danger", icon_key="owner")],
    ])


# ── Help Pages (paginated, Yuki-style) ─────────────────────────────────────

def help_keyboard(page: int, total_pages: int) -> Markup:
    nav = []
    if page > 1:
        nav.append(pbtn(t("buttons.prev"), callback_data=f"help_{page - 1}", style="primary", icon_key="back"))
    nav.append(pbtn(f"{page}/{total_pages}", callback_data="noop", style="primary", icon_key="getting_started"))
    if page < total_pages:
        nav.append(pbtn(t("buttons.next"), callback_data=f"help_{page + 1}", style="primary", icon_key="next"))

    return Markup([
        nav,
        [pbtn(t("buttons.home"), callback_data="home", style="success", icon_key="home")],
    ])


# ── New Features Pages ──────────────────────────────────────────────────

def group_start_keyboard() -> Markup:
    """Simple single-button panel shown when /start is used inside a
    group — full DM welcome panel would be too much there."""
    add_url = f"https://t.me/{settings.bot_username}?startgroup=true"
    return Markup([[pbtn(t("buttons.add_me"), url=add_url, style="success", icon_key="add")]])


def back_home() -> Markup:
    return Markup([[pbtn(t("buttons.home"), callback_data="home", style="success", icon_key="home")]])


def chat_prompt_buttons() -> Markup:
    return Markup([
        [pbtn(t("buttons.soft_mood"), callback_data="prompt_soft", style="primary", icon_key="mood"),
         pbtn(t("buttons.funny_mood"), callback_data="prompt_funny", style="primary", icon_key="mood")],
        [pbtn(t("buttons.caring_mood"), callback_data="prompt_caring", style="primary", icon_key="mood"),
         pbtn(t("buttons.reset_memory"), callback_data="reset_memory", style="danger", icon_key="reset")],
        [pbtn(t("buttons.home"), callback_data="home", style="success", icon_key="home")],
    ])