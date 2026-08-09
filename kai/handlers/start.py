from __future__ import annotations

import sys
import time
from html import escape

from telegram import Update
from telegram.constants import ChatType
from telegram.ext import ContextTypes

from kai.core.config import settings
from kai.core.database import store
from kai.core.locals import t
from kai.handlers.admin import STARTED_AT, _fmt_uptime
from kai.utils.keyboards import group_start_keyboard, main_menu
from kai.utils.premium import render


async def _log_new_user(context: ContextTypes.DEFAULT_TYPE, user) -> None:
    if not settings.log_group_id:
        print("[start] LOG_GROUP_ID not set in .env — skipping new-user log", file=sys.stderr)
        return
    name = escape(user.full_name or "Unknown")
    username = f"@{user.username}" if user.username else "no username"
    text = render(
        f":sparkle: <b>New user started Kai</b>\n\n"
        f":dot2: <b>Name:</b> {name}\n"
        f":dot2: <b>Username:</b> {escape(username)}\n"
        f":id: <b>User ID:</b> <code>{user.id}</code>"
    )
    try:
        await context.bot.send_message(settings.log_group_id, text, parse_mode="HTML")
    except Exception as exc:
        print(f"[start] Failed to send new-user log: {exc!r}", file=sys.stderr)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    chat = update.effective_chat
    if not user or not chat:
        return

    # Group chats get a simple "online" status panel — the full DM
    # welcome panel is too much noise for a group.
    if chat.type in (ChatType.GROUP, ChatType.SUPERGROUP):
        # Opportunistic backfill: if this group was already using Kai
        # before group-join tracking existed, this ensures it still gets
        # counted the moment anyone touches /start (or any message, see
        # chat.py's track_activity) instead of staying stuck at 0.
        await store.track_group(chat.id, chat.title)

        uptime = _fmt_uptime(int(time.time() - STARTED_AT))
        text = t("panels.group_start", uptime=uptime)
        keyboard = group_start_keyboard()

        if settings.start_image:
            try:
                await chat.send_photo(
                    photo=settings.start_image,
                    caption=text,
                    parse_mode="HTML",
                    reply_markup=keyboard,
                )
                return
            except Exception:
                pass  # fall through to plain text below

        await update.effective_message.reply_html(text, reply_markup=keyboard)
        return

    # Only count/register a user when they start Kai in a private DM —
    # /start can also fire in groups (e.g. via deep link), and we don't
    # want group members counted as "users" unless they've actually
    # opened a DM with the bot.
    is_new = await store.touch_user(user.id, user.full_name, user.username)
    if is_new:
        await _log_new_user(context, user)
        if context.args and context.args[0].startswith("ref_"):
            try:
                referrer_id = int(context.args[0].split("_", 1)[1])
                from kai.handlers.referral import handle_referral
                await handle_referral(context, user.id, referrer_id)
            except (ValueError, IndexError):
                pass

    text = t("start.welcome", name=escape(user.first_name or "friend"))

    if settings.start_image:
        try:
            await chat.send_photo(
                photo=settings.start_image,
                caption=text,
                parse_mode="HTML",
                reply_markup=main_menu(),
            )
            return
        except Exception:
            # Image failed (bad file_id / URL) — fall back to plain text
            # so the bot never silently fails to greet the user.
            pass

    await update.effective_message.reply_html(text, reply_markup=main_menu())