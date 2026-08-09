from __future__ import annotations

import asyncio

from telegram import Update
from telegram.error import Forbidden, TelegramError
from telegram.ext import ContextTypes

from kai.core.config import settings
from kai.core.database import store
from kai.utils.premium import render


def _is_owner(user_id: int | None) -> bool:
    return bool(user_id and settings.owner_id and user_id == settings.owner_id)


async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Owner-only. Reply to ANY message (text, photo, video, document,
    animation — with premium emoji / HTML formatting / inline buttons,
    exactly as composed) with /broadcast to copy that exact message to
    every user who has DM'd Kai. Uses Telegram's copy_message, which
    preserves formatting entities and media 1:1, and explicitly forwards
    the original inline keyboard so buttons survive too."""
    user = update.effective_user
    msg = update.effective_message

    if not _is_owner(user.id if user else None):
        await msg.reply_html(render(":warning: This is an owner-only command."))
        return

    source = msg.reply_to_message
    if not source:
        await msg.reply_html(
            render(
                "Reply to the message you want to broadcast (text, photo, video, "
                "document — with any formatting/buttons) and run <code>/broadcast</code> :sparkle:"
            )
        )
        return

    dm_ids = await store.get_all_dm_user_ids()
    group_ids = await store.get_all_group_ids()

    if not dm_ids and not group_ids:
        await msg.reply_html(render(":warning: No DM users or groups to broadcast to yet."))
        return

    status = await msg.reply_html(
        render(
            f":rocket: <b>Broadcasting…</b>\n\n"
            f":users: Total Users: <b>{len(dm_ids)}</b>\n"
            f":group: Total Groups: <b>{len(group_ids)}</b>"
        )
    )

    dm_sent = dm_blocked = dm_failed = 0
    group_sent = group_failed = 0

    for uid in dm_ids:
        try:
            await context.bot.copy_message(
                chat_id=uid,
                from_chat_id=source.chat_id,
                message_id=source.message_id,
                reply_markup=source.reply_markup,  # preserves buttons exactly
            )
            dm_sent += 1
        except Forbidden:
            await store.mark_blocked(uid)
            dm_blocked += 1
        except TelegramError:
            dm_failed += 1
        await asyncio.sleep(0.05)

    for gid in group_ids:
        try:
            await context.bot.copy_message(
                chat_id=gid,
                from_chat_id=source.chat_id,
                message_id=source.message_id,
                reply_markup=source.reply_markup,
            )
            group_sent += 1
        except Forbidden:
            # Bot was removed from this group — clean it up.
            await store.remove_group(gid)
            group_failed += 1
        except TelegramError:
            group_failed += 1
        await asyncio.sleep(0.05)

    await status.edit_text(
        render(
            f":check: <b>Broadcast complete</b>\n\n"
            f":users: Total Users: <b>{len(dm_ids)}</b>  •  :group: Total Groups: <b>{len(group_ids)}</b>\n\n"
            f":dot2: Sent to Users: <b>{dm_sent}</b>\n"
            f":banned: Blocked (Users): <b>{dm_blocked}</b>\n"
            f":warning: Failed (Users): <b>{dm_failed}</b>\n\n"
            f":dot2: Sent to Groups: <b>{group_sent}</b>\n"
            f":warning: Failed (Groups): <b>{group_failed}</b>"
        ),
        parse_mode="HTML",
    )