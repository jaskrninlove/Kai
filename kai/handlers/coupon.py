from __future__ import annotations

import secrets
import string
import time

from telegram import Update
from telegram.ext import ContextTypes

from kai.core.config import settings
from kai.core.database import store
from kai.utils.premium import render


def _is_owner(user_id: int | None) -> bool:
    return bool(user_id and settings.owner_id and user_id == settings.owner_id)


def _gen_code(length: int = 8) -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


async def create_coupon(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/createcoupon <amount> <max_uses> <minutes_valid> [custom_code]
    Owner only. Generates a random code unless you supply your own.
    Example: /createcoupon 500 50 60  -> $500 each, 50 people, valid 1 hour
             /createcoupon 500 50 60 WELCOME  -> same but code = WELCOME
    """
    user = update.effective_user
    if not _is_owner(user.id if user else None):
        await update.effective_message.reply_html(render(":warning: Owner-only command."))
        return

    args = context.args
    if len(args) < 3:
        await update.effective_message.reply_html(
            render(
                "Usage: <code>/createcoupon [amount] [max_uses] [minutes_valid] [code?]</code>\n"
                "Example: <code>/createcoupon 500 50 60</code> — $500 each, 50 people, valid 1 hour :gift:"
            )
        )
        return

    try:
        amount = int(args[0])
        max_uses = int(args[1])
        minutes_valid = int(args[2])
    except ValueError:
        await update.effective_message.reply_html(render(":warning: Amount, max uses, and minutes must all be numbers."))
        return

    if amount <= 0 or max_uses <= 0 or minutes_valid <= 0:
        await update.effective_message.reply_html(render(":warning: All values must be positive."))
        return

    code = args[3].upper() if len(args) > 3 else _gen_code()
    expires_at = time.time() + minutes_valid * 60

    await store.create_coupon(code, amount, max_uses, expires_at, user.id)

    text = render(
        f":gift: <b>Coupon created!</b>\n\n"
        f":dot2: <b>Code:</b> <code>{code}</code>\n"
        f":money: <b>Reward:</b> ${amount} each\n"
        f":users: <b>Max uses:</b> {max_uses}\n"
        f":clock: <b>Valid for:</b> {minutes_valid} minute(s)\n\n"
        f"Share it — anyone can redeem with <code>/redeem {code}</code> :sparkle:"
    )
    await update.effective_message.reply_html(text)


async def redeem(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/redeem <code> — anyone can use this to claim a coupon."""
    user = update.effective_user
    if not context.args:
        await update.effective_message.reply_html(render("Usage: <code>/redeem CODE</code> :gift:"))
        return

    code = context.args[0].upper()
    ok, reason, amount = await store.redeem_coupon(code, user.id, user.first_name)

    if ok:
        await update.effective_message.reply_html(
            render(f":sparkle: <b>Coupon redeemed!</b> +<b>${amount}</b> added to your wallet :money:")
        )
        return

    messages = {
        "not_found": ":warning: That coupon code doesn't exist.",
        "expired": ":warning: This coupon has expired.",
        "already_used": ":warning: You've already redeemed this coupon.",
        "maxed_out": ":warning: This coupon has been fully claimed — better luck next time!",
    }
    await update.effective_message.reply_html(render(messages.get(reason, ":warning: Couldn't redeem that coupon.")))