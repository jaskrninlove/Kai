from __future__ import annotations

import asyncio
import time
from html import escape

from telegram import Update
from telegram.error import TelegramError
from telegram.ext import ContextTypes

from kai.core.config import settings
from kai.core.database import store
from kai.utils.premium import render


def _is_owner(user_id: int | None) -> bool:
    return bool(user_id and settings.owner_id and user_id == settings.owner_id)


async def _try_pin(context: ContextTypes.DEFAULT_TYPE, chat_id: int, message_id: int) -> None:
    """Best-effort pin. If Kai isn't admin / doesn't have pin rights in
    that chat, this silently does nothing — never raises, never blocks
    the broadcast."""
    try:
        await context.bot.pin_chat_message(chat_id, message_id, disable_notification=True)
    except TelegramError:
        pass
    except Exception:
        pass


async def _broadcast_text(context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    """Sends the given HTML text to every group Kai is in AND every DM
    user, pinning it where possible (silently skipped where not)."""
    group_ids = await store.get_all_group_ids()
    dm_ids = await store.get_all_dm_user_ids()

    for chat_id in group_ids:
        try:
            msg = await context.bot.send_message(chat_id, text, parse_mode="HTML")
            await _try_pin(context, chat_id, msg.message_id)
        except TelegramError:
            pass
        await asyncio.sleep(0.05)

    for user_id in dm_ids:
        try:
            msg = await context.bot.send_message(user_id, text, parse_mode="HTML")
            await _try_pin(context, user_id, msg.message_id)
        except TelegramError:
            pass
        await asyncio.sleep(0.05)


async def start_auction(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/auction <item name> <starting_bid> <minutes> — owner only.
    Starts ONE global auction and broadcasts it to every group Kai is in
    and every DM user, pinning it where Kai has permission (silently
    skipped where it doesn't). /bid then works from anywhere."""
    user = update.effective_user
    if not _is_owner(user.id if user else None):
        await update.effective_message.reply_html(render(":warning: Owner-only command."))
        return

    if await store.get_active_auction():
        await update.effective_message.reply_html(render(":warning: An auction is already running."))
        return

    args = context.args
    if len(args) < 3:
        await update.effective_message.reply_html(
            render("Usage: <code>/auction [item name] [starting_bid] [minutes]</code> — bid & minutes go last :dot2:")
        )
        return

    try:
        minutes = int(args[-1])
        starting_bid = int(args[-2])
        item_name = " ".join(args[:-2]).strip()
    except ValueError:
        await update.effective_message.reply_html(render(":warning: Starting bid and minutes must be numbers."))
        return

    if not item_name:
        await update.effective_message.reply_html(render(":warning: Give the item a name."))
        return
    if minutes <= 0 or starting_bid < 0:
        await update.effective_message.reply_html(render(":warning: Minutes and starting bid must be positive."))
        return

    ends_at = time.time() + minutes * 60
    await store.start_auction(item_name, starting_bid, ends_at, user.id)

    text = render(
        f":gift: <b>Kai's Auction is open!</b>\n\n"
        f":sparkle: <b>Item:</b> {escape(item_name)}\n"
        f":money: <b>Starting bid:</b> ${starting_bid}\n"
        f":clock: <b>Ends in:</b> {minutes} minute(s)\n\n"
        f"Bid from anywhere with <code>/bid [amount]</code> :fire:"
    )

    await update.effective_message.reply_html(render(":rocket: Starting the auction and broadcasting it everywhere…"))
    await _broadcast_text(context, text)

    context.job_queue.run_once(_auction_timeout, when=minutes * 60, name="auction_end")


async def bid(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Works from any group or DM — bids always apply to the one global auction."""
    user = update.effective_user

    auction = await store.get_active_auction()
    if not auction:
        await update.effective_message.reply_html(render(":dot2: No auction running right now."))
        return

    if not context.args or not context.args[0].isdigit():
        await update.effective_message.reply_html(render("Usage: <code>/bid [amount]</code> :dot2:"))
        return
    amount = int(context.args[0])

    ok, reason, info = await store.place_bid(user.id, user.first_name, amount)
    if not ok:
        if reason == "too_low":
            await update.effective_message.reply_html(render(f":warning: Bid must be higher than the current bid of <b>${info}</b>."))
        elif reason == "insufficient":
            await update.effective_message.reply_html(render(f":warning: You only have <b>${info}</b>."))
        else:
            await update.effective_message.reply_html(render(":warning: No active auction."))
        return

    await update.effective_message.reply_html(
        render(f":fire: <b>{escape(user.first_name)}</b> is now the highest bidder at <b>${amount}</b>!")
    )


async def _auction_timeout(context: ContextTypes.DEFAULT_TYPE) -> None:
    auction = await store.end_auction()
    if not auction:
        return

    winner_id = auction.get("current_bidder")
    winner_name = auction.get("current_bidder_name")
    item_name = auction["item_name"]

    if winner_id:
        text = render(
            f":crown: <b>Auction ended!</b>\n\n"
            f"<b>{escape(winner_name)}</b> won <b>{escape(item_name)}</b> for <b>${auction['current_bid']}</b> :sparkle:\n"
            f"It's now on their profile as a collectible."
        )
    else:
        text = render(f":dot2: The auction for <b>{escape(item_name)}</b> ended with no bids.")

    await _broadcast_text(context, text)