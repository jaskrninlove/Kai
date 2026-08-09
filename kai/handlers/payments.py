from __future__ import annotations

import time
from html import escape
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatType
from telegram.ext import ContextTypes

from kai.core.config import settings
from kai.core.database import store
from kai.utils.premium import render


async def show_permanent_shield_payment(query) -> None:
    """Called from callbacks.py when the user taps 'Permanent Shield'."""
    user = query.from_user
    await store.set_pending_shield_payment(user.id, user.first_name or "friend", user.username)

    text = render(
        f":shield: <b>Permanent Shield — ₹{settings.permanent_shield_price_inr}</b>\n\n"
        f"Pay <b>₹{settings.permanent_shield_price_inr}</b> to:\n"
        f":dot2: UPI ID: <code>{escape(settings.upi_id or 'not set — ask the owner')}</code>\n\n"
        f"Once paid, come back here and send a screenshot of the payment 📸 — "
        f"Kai will pass it straight to the owner for a quick check :sparkle:"
    )

    if settings.upi_qr_image:
        try:
            qr_path = Path(settings.upi_qr_image)
            if qr_path.is_file():
                # Local file on disk (e.g. assets/qr.jpg) — must open in
                # binary mode; a bare path string won't work with PTB.
                with open(qr_path, "rb") as qr_file:
                    await query.message.reply_photo(photo=qr_file, caption=text, parse_mode="HTML")
            else:
                # Otherwise treat it as a URL or a Telegram file_id.
                await query.message.reply_photo(photo=settings.upi_qr_image, caption=text, parse_mode="HTML")
            return
        except Exception:
            pass

    await query.message.reply_html(text)


async def handle_payment_screenshot(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Register as a PHOTO handler in private chats. If the sender has a
    pending shield payment request, forward the screenshot to the owner
    with Approve/Reject buttons."""
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not msg or not msg.photo or not user or not chat or chat.type != ChatType.PRIVATE:
        return

    pending = await store.get_pending_shield_payment(user.id)
    if not pending:
        return  # not waiting on a payment from this user — ignore, let other handlers run

    if not settings.log_group_id and not settings.owner_id:
        await msg.reply_html(render(":warning: Payment review isn't configured yet — ask the owner to set LOG_GROUP_ID or OWNER_ID."))
        return

    target_chat = settings.log_group_id or settings.owner_id

    username_part = f" (@{escape(user.username)})" if user.username else ""
    caption = render(
        f":gift: <b>Permanent Shield payment request</b>\n\n"
        f":dot2: <b>From:</b> {escape(user.first_name or 'friend')}{username_part}\n"
        f":id: <b>User ID:</b> <code>{user.id}</code>\n"
        f":dot2: <b>Amount:</b> ₹{settings.permanent_shield_price_inr}"
    )

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Approve", callback_data=f"shieldpay_ok:{user.id}"),
            InlineKeyboardButton("❌ Reject", callback_data=f"shieldpay_no:{user.id}"),
        ]
    ])

    try:
        await context.bot.send_photo(
            target_chat,
            photo=msg.photo[-1].file_id,
            caption=caption,
            parse_mode="HTML",
            reply_markup=keyboard,
        )
    except Exception as exc:
        await msg.reply_html(render(f":warning: Couldn't send your screenshot to the owner — try again in a bit. ({exc})"))
        return

    await msg.reply_html(
        render(":gift: Your request has been sent to the owner — sit tight, they'll check it soon :sparkle:")
    )


async def approve_shield_payment(user_id: int, context: ContextTypes.DEFAULT_TYPE) -> None:
    await store.set_shield_until(user_id, time.time() + store.PERMANENT_SHIELD_DURATION)
    await store.clear_pending_shield_payment(user_id)
    try:
        await context.bot.send_message(
            user_id,
            render(":shield: <b>Permanent Shield protection is activated!</b> Your request has been approved :sparkle:"),
            parse_mode="HTML",
        )
    except Exception:
        pass


async def reject_shield_payment(user_id: int, context: ContextTypes.DEFAULT_TYPE) -> None:
    await store.clear_pending_shield_payment(user_id)
    try:
        await context.bot.send_message(
            user_id,
            render(":warning: Your payment couldn't be verified — please contact support if you think this is a mistake."),
            parse_mode="HTML",
        )
    except Exception:
        pass