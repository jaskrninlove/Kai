from __future__ import annotations

import re
from html import escape

from telegram import Update
from telegram.constants import ChatAction, ChatType
from telegram.ext import ContextTypes

from kai.core.config import settings
from kai.core.database import store
from kai.utils.brain import brain
from kai.utils.premium import render

MENTION_RE = re.compile(r"@\w+", re.I)


def _clean_group_text(text: str, bot_username: str | None) -> str:
    if bot_username:
        text = re.sub(fr"@{re.escape(bot_username)}", "", text, flags=re.I)
    return text.strip()


async def _should_reply(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    msg = update.effective_message
    chat = update.effective_chat
    if not msg or not chat or not msg.text:
        return False
    if chat.type == ChatType.PRIVATE:
        return True

    mode = settings.group_reply_mode
    if mode == "private_only":
        return False
    if mode == "always":
        return True

    me = context.bot.username or ""
    text = msg.text.lower()
    mentioned = bool(me and f"@{me.lower()}" in text)
    replied_to_bot = bool(msg.reply_to_message and msg.reply_to_message.from_user and msg.reply_to_message.from_user.id == context.bot.id)
    name_called = bool(re.search(r"\bkai\b", text, re.I))
    return mentioned or replied_to_bot or name_called


async def chat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    chat_obj = update.effective_chat
    if not msg or not msg.text or not user or not chat_obj:
        return
    if not await _should_reply(update, context):
        return

    text = _clean_group_text(msg.text, context.bot.username)
    if not text:
        text = "Hi Kai"

    # Only count someone as a "user" in stats if this is a private DM.
    # Talking to Kai inside a group (via mention/reply) doesn't register
    # them as a DM user — same rule as /start.
    if chat_obj.type == ChatType.PRIVATE:
        await store.touch_user(user.id, user.full_name, user.username)

    await context.bot.send_chat_action(chat_id=chat_obj.id, action=ChatAction.TYPING)

    answer = await brain.reply(
        user_id=user.id,
        user_name=user.first_name or user.full_name or "friend",
        text=text,
        chat_type=chat_obj.type,
    )

    # Telegram message limit is 4096 chars. Keep chunks safe.
    chunks = [answer[i:i + 3900] for i in range(0, len(answer), 3900)] or [answer]
    for chunk in chunks:
        await msg.reply_text(chunk, disable_web_page_preview=True)

    from kai.handlers.stickers import maybe_send_random_sticker
    await maybe_send_random_sticker(context, chat_obj.id)


async def unknown(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Fallback for unrecognized /commands.

    Stays silent in groups/supergroups — other bots in the same chat may
    own commands like /id or /info, so replying there is spammy and
    confusing. Only responds in private DMs, where there's no ambiguity.
    """
    chat_obj = update.effective_chat
    if not chat_obj or chat_obj.type != ChatType.PRIVATE:
        return

    command = escape(update.effective_message.text if update.effective_message else "")
    await update.effective_message.reply_html(
        render(f":warning: Unknown command: <code>{command}</code>\nTry /help :chat:")
    )


async def track_activity(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Runs on EVERY group text message (not just ones Kai replies to) to
    power the Chat Top / Global Chat leaderboards. Register this as a
    non-blocking handler in a separate group so it never interferes with
    normal message handling:
        app.add_handler(MessageHandler(filters.TEXT & filters.ChatType.GROUPS, track_activity, block=False), group=5)
    """
    msg = update.effective_message
    user = update.effective_user
    chat_obj = update.effective_chat
    if not msg or not msg.text or not user or not chat_obj:
        return
    if user.is_bot:
        return
    await store.record_activity(chat_obj.id, user.id, user.first_name)
    # Backfill display name for leaderboards — covers users who never ran
    # a wallet command themselves (e.g. only ever appeared as a steal target).
    await store.sync_name(user.id, user.first_name)
    # Opportunistic backfill — covers groups Kai was already in before
    # join-tracking existed, or if a join event was ever missed.
    await store.track_group(chat_obj.id, chat_obj.title)