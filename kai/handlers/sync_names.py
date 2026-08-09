from __future__ import annotations

from telegram import Update
from telegram.constants import ChatType
from telegram.error import TelegramError
from telegram.ext import ContextTypes

from kai.core.config import settings
from kai.core.database import store
from kai.utils.premium import render


def _is_owner(user_id: int | None) -> bool:
    return bool(user_id and settings.owner_id and user_id == settings.owner_id)


async def sync_names(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Owner-only. Run in a group to force-refresh display names for every
    known user_id in that group's charm/activity/wallet records, using
    Telegram's get_chat_member — fixes stale 'friend' entries without
    waiting for those users to send a new message."""
    user = update.effective_user
    chat = update.effective_chat
    if not _is_owner(user.id if user else None):
        await update.effective_message.reply_text("Owner-only command 👑")
        return
    if not chat or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        await update.effective_message.reply_text("Run this inside the group you want to fix.")
        return

    user_ids = await store.get_known_user_ids(chat.id)
    if not user_ids:
        await update.effective_message.reply_text("No known users to sync in this group yet.")
        return

    status = await update.effective_message.reply_text(f"Syncing {len(user_ids)} names…")

    fixed = 0
    failed = 0
    for uid in user_ids:
        try:
            member = await context.bot.get_chat_member(chat.id, uid)
            name = member.user.first_name or member.user.full_name
            if name:
                await store.sync_name(uid, name)
                fixed += 1
        except TelegramError:
            failed += 1
            continue

    await status.edit_text(
        render(f":check: Synced <b>{fixed}</b> names. ({failed} skipped — left the group or inaccessible.)")
    )