from __future__ import annotations

from html import escape

from telegram import Update
from telegram.ext import ContextTypes

from kai.core.config import settings
from kai.core.database import store
from kai.utils.premium import render


def _is_owner(user_id: int | None) -> bool:
    return bool(user_id and settings.owner_id and user_id == settings.owner_id)


async def _resolve_target(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Resolve a target user from a reply, or a numeric user_id argument.
    Returns (user_id, display_name) or (None, None) if not resolvable."""
    msg = update.effective_message
    if msg.reply_to_message and msg.reply_to_message.from_user:
        u = msg.reply_to_message.from_user
        return u.id, u.first_name
    if context.args and context.args[0].isdigit():
        uid = int(context.args[0])
        return uid, str(uid)
    return None, None


async def ban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not _is_owner(user.id if user else None):
        await update.effective_message.reply_html(render(":warning: This is an owner-only command."))
        return

    target_id, target_name = await _resolve_target(update, context)
    if not target_id:
        await update.effective_message.reply_html(
            render("Usage: reply to a user's message with <code>/ban</code>, or <code>/ban 123456789</code> :warning:")
        )
        return

    await store.ban_user(target_id)
    await update.effective_message.reply_html(
        render(f":banned: <b>{escape(str(target_name))}</b> has been banned from using Kai.")
    )

    try:
        await context.bot.send_message(
            target_id,
            render(":banned: You've been banned from using Kai. Contact the owner if you think this is a mistake."),
            parse_mode="HTML",
        )
    except Exception:
        pass  # user may have blocked the bot, or never DM'd it — safe to ignore


async def unban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not _is_owner(user.id if user else None):
        await update.effective_message.reply_html(render(":warning: This is an owner-only command."))
        return

    target_id, target_name = await _resolve_target(update, context)
    if not target_id:
        await update.effective_message.reply_html(
            render("Usage: reply to a user's message with <code>/unban</code>, or <code>/unban 123456789</code> :warning:")
        )
        return

    await store.unban_user(target_id)
    await update.effective_message.reply_html(
        render(f":check: <b>{escape(str(target_name))}</b> has been unbanned.")
    )

    try:
        await context.bot.send_message(
            target_id,
            render(":sparkle: You've been unbanned — welcome back!"),
            parse_mode="HTML",
        )
    except Exception:
        pass


async def ban_gate(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Enforcement hook. Register this in its OWN early handler group (e.g.
    group=-1) so it runs before every other handler and blocks banned
    users bot-wide. Use telegram.ext.ApplicationHandlerStop to actually
    stop further processing:

        from telegram.ext import ApplicationHandlerStop
        app.add_handler(MessageHandler(filters.ALL, ban_gate), group=-1)

    and inside this function, raise ApplicationHandlerStop() if banned.
    """
    user = update.effective_user
    if not user:
        return
    if await store.is_banned(user.id):
        from telegram.ext import ApplicationHandlerStop
        raise ApplicationHandlerStop()