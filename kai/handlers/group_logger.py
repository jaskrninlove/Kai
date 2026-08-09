from __future__ import annotations

import sys
from html import escape

from telegram import ChatMemberUpdated, Update
from telegram.constants import ChatMemberStatus
from telegram.ext import ContextTypes

from kai.core.config import settings
from kai.core.database import store
from kai.utils.premium import render

_ACTIVE_STATUSES = {ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER}
_INACTIVE_STATUSES = {ChatMemberStatus.LEFT, ChatMemberStatus.BANNED}


def _extract_transition(update: ChatMemberUpdated) -> tuple[bool, bool]:
    """Returns (just_joined, just_left) for the BOT's own membership change."""
    old_status = update.old_chat_member.status
    new_status = update.new_chat_member.status
    just_joined = old_status in _INACTIVE_STATUSES and new_status in _ACTIVE_STATUSES
    just_left = old_status in _ACTIVE_STATUSES and new_status in _INACTIVE_STATUSES
    return just_joined, just_left


async def on_my_chat_member(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Fires whenever the BOT's own membership status changes in a chat —
    i.e. someone adds Kai to a group, removes it, or promotes/demotes it.
    Requires this handler registered as:
        app.add_handler(ChatMemberHandler(on_my_chat_member, ChatMemberHandler.MY_CHAT_MEMBER))
    """
    result = update.my_chat_member
    if not result:
        return
    if not settings.log_group_id:
        print("[group_logger] LOG_GROUP_ID not set in .env — skipping", file=sys.stderr)
        return

    just_joined, just_left = _extract_transition(result)
    if not (just_joined or just_left):
        return  # e.g. admin promotion with no join/leave — ignore

    chat = result.chat
    actor = result.from_user  # who performed the action

    chat_title = escape(chat.title or chat.full_name or str(chat.id))
    actor_name = escape(actor.full_name if actor else "Unknown")
    actor_link = f"tg://user?id={actor.id}" if actor else None

    try:
        member_count = await context.bot.get_chat_member_count(chat.id)
    except Exception:
        member_count = "N/A"

    if just_joined:
        await store.track_group(chat.id, chat.title)
        text = render(
            f":sparkle: <b>Kai added to a new group</b>\n\n"
            f":group: <b>Group:</b> {chat_title}\n"
            f":id: <b>Chat ID:</b> <code>{chat.id}</code>\n"
            f":users: <b>Members:</b> {member_count}\n"
            f":dot2: <b>Added by:</b> "
            + (f'<a href="{actor_link}">{actor_name}</a>' if actor_link else actor_name)
        )
    else:
        await store.remove_group(chat.id)
        text = render(
            f":warning: <b>Kai removed from a group</b>\n\n"
            f":group: <b>Group:</b> {chat_title}\n"
            f":id: <b>Chat ID:</b> <code>{chat.id}</code>\n"
            f":dot2: <b>Removed by:</b> "
            + (f'<a href="{actor_link}">{actor_name}</a>' if actor_link else actor_name)
        )

    try:
        await context.bot.send_message(settings.log_group_id, text, parse_mode="HTML")
    except Exception as exc:
        print(f"[group_logger] Failed to send log message: {exc!r}", file=sys.stderr)