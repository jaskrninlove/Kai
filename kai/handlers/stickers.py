from __future__ import annotations

import random

from telegram import Update
from telegram.ext import ContextTypes

from kai.core.config import settings
from kai.core.database import store
from kai.utils.premium import render


def _is_owner(user_id: int | None) -> bool:
    return bool(user_id and settings.owner_id and user_id == settings.owner_id)


async def add_sticker(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/addsticker — owner only. Reply to a sticker with this command to
    add it to Kai's pool (used for random sends + sticker-reply-to-sticker)."""
    user = update.effective_user
    msg = update.effective_message
    if not _is_owner(user.id if user else None):
        await msg.reply_html(render(":warning: Owner-only command."))
        return

    if not msg.reply_to_message or not msg.reply_to_message.sticker:
        await msg.reply_html(render("Reply to a sticker with <code>/addsticker</code> to add it :dot2:"))
        return

    file_id = msg.reply_to_message.sticker.file_id
    added = await store.add_sticker(file_id, user.id)
    count = await store.get_sticker_count()

    if added:
        await msg.reply_html(render(f":check: Sticker added! Kai's pool now has <b>{count}</b> sticker(s)."))
    else:
        await msg.reply_html(render(":dot2: That sticker's already in the pool."))


async def handle_sticker_reply(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """If someone replies to one of Kai's OWN messages with a sticker,
    Kai replies back with a random sticker from the pool."""
    msg = update.effective_message
    if not msg or not msg.sticker:
        return
    if not msg.reply_to_message or not msg.reply_to_message.from_user:
        return
    if msg.reply_to_message.from_user.id != context.bot.id:
        return  # they replied to someone else's message, not Kai's

    sticker_id = await store.get_random_sticker()
    if sticker_id:
        try:
            await msg.reply_sticker(sticker_id)
        except Exception:
            pass


async def maybe_send_random_sticker(context: ContextTypes.DEFAULT_TYPE, chat_id: int, chance: float = 0.15) -> None:
    """Call this after Kai sends a normal chat reply — with `chance`
    probability, follow up with a random sticker from the pool."""
    if random.random() >= chance:
        return
    sticker_id = await store.get_random_sticker()
    if not sticker_id:
        return
    try:
        await context.bot.send_sticker(chat_id, sticker_id)
    except Exception:
        pass