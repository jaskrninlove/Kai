from __future__ import annotations

from html import escape

from telegram import InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from kai.core.config import settings
from kai.core.database import store
from kai.core.locals import t
from kai.utils.help_content import render_help_page
from kai.handlers.charm import buy_shield_2hr, leaderboard_keyboard, render_leaderboard, render_profile, render_wallet
from kai.handlers.payments import approve_shield_payment, reject_shield_payment, show_permanent_shield_payment
from kai.utils.keyboards import (
    back_home,
    chat_prompt_buttons,
    help_keyboard,
    main_menu,
    pbtn,
)


async def _edit(query, text: str, keyboard: InlineKeyboardMarkup | None = None, parse_mode: str | None = "HTML") -> None:
    """Edit text or caption depending on whether /start used a photo."""
    msg = query.message
    if msg and getattr(msg, "photo", None):
        await query.edit_message_caption(caption=text, parse_mode=parse_mode, reply_markup=keyboard)
    else:
        await query.edit_message_text(text, parse_mode=parse_mode, reply_markup=keyboard)


async def callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query:
        return
    await query.answer()
    data = query.data or "home"

    if data == "noop":
        return

    if data == "reset_memory":
        user = query.from_user
        await store.clear_user_memory(user.id)
        await _edit(query, t("prompts.memory_cleared"), back_home(), parse_mode=None)
        return

    if data.startswith("prompt_"):
        key_map = {
            "prompt_soft": "prompts.soft",
            "prompt_funny": "prompts.funny",
            "prompt_caring": "prompts.caring",
        }
        key = key_map.get(data)
        text = t(key) if key else t("panels.home")
        await _edit(query, text, back_home(), parse_mode=None)
        return

    if data == "chatmode":
        await _edit(query, t("panels.chatmode"), chat_prompt_buttons())
        return

    if data.startswith("help_"):
        page = int(data.split("_", 1)[1])
        text, total = render_help_page(page)
        await _edit(query, text, help_keyboard(page, total))
        return

    if data.startswith("lb_"):
        kind = data.split("_", 1)[1]
        chat = query.message.chat if query.message else None
        text = await render_leaderboard(kind, chat.id if chat and chat.type != "private" else None)
        await _edit(query, text, leaderboard_keyboard(kind))
        return

    if data == "profile_view":
        text = await render_profile(query.from_user, query.message.chat if query.message else None)
        keyboard = InlineKeyboardMarkup([
            [pbtn("Wallet", callback_data="wallet_view", style="primary", icon_key="wallet"),
             pbtn("Leaderboard", callback_data="lb_rich", style="primary")],
        ])
        await _edit(query, text, keyboard)
        return

    if data == "wallet_view":
        text = await render_wallet(query.from_user)
        keyboard = InlineKeyboardMarkup([[pbtn("Profile", callback_data="profile_view", style="primary", icon_key="profile")]])
        await _edit(query, text, keyboard)
        return

    if data == "shield_2hr":
        result_text = await buy_shield_2hr(query.from_user)
        await query.message.reply_html(result_text)
        return

    if data == "shield_permanent":
        await show_permanent_shield_payment(query)
        return

    if data.startswith("shieldpay_"):
        # Owner-only — Approve/Reject buttons on the forwarded screenshot.
        if not settings.owner_id or query.from_user.id != settings.owner_id:
            await query.answer("Owner only.", show_alert=True)
            return
        action, user_id_str = data.split(":", 1)
        target_user_id = int(user_id_str)
        if action == "shieldpay_ok":
            await approve_shield_payment(target_user_id, context)
            await query.edit_message_caption(caption=(query.message.caption or "") + "\n\n✅ Approved")
        else:
            await reject_shield_payment(target_user_id, context)
            await query.edit_message_caption(caption=(query.message.caption or "") + "\n\n❌ Rejected")
        return

    # "home" and anything unrecognized falls back to the main menu
    name = query.from_user.first_name or "friend"
    await _edit(query, t("panels.home", name=escape(name)), main_menu())