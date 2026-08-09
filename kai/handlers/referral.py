from __future__ import annotations

from html import escape

from telegram import Update
from telegram.ext import ContextTypes

from kai.core.config import settings
from kai.core.database import store
from kai.utils.premium import render

# referral count -> dollar reward, awarded once when a user FIRST reaches that count
MILESTONES: dict[int, int] = {
    5: 5000,
    10: 10000,
    20: 20000,
    50: 50000,
}


async def handle_referral(context: ContextTypes.DEFAULT_TYPE, new_user_id: int, referrer_id: int) -> None:
    """Call this from start.py when a brand-new user's /start deep-link
    payload was 'ref_<referrer_id>'. Increments the referrer's count and
    pays out a milestone bonus if this referral just crossed one."""
    if referrer_id == new_user_id:
        return  # can't refer yourself

    count = await store.increment_referral_count(referrer_id)
    reward = MILESTONES.get(count)
    if not reward:
        return
    if await store.has_claimed_milestone(referrer_id, count):
        return

    await store.mark_milestone_claimed(referrer_id, count)
    await store.add_coins(referrer_id, reward)

    try:
        await context.bot.send_message(
            referrer_id,
            render(
                f":trophy: <b>Referral Milestone!</b>\n\n"
                f"You've referred <b>{count}</b> people — that's a <b>${reward}</b> bonus! :sparkle:"
            ),
            parse_mode="HTML",
        )
    except Exception:
        pass


async def invite(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/invite — shows the user's referral link and milestone progress."""
    user = update.effective_user
    if not user:
        return

    count = await store.get_referral_count(user.id)
    link = f"https://t.me/{settings.bot_username}?start=ref_{user.id}"

    upcoming = sorted(m for m in MILESTONES if m > count)
    if upcoming:
        next_milestone = upcoming[0]
        remaining = next_milestone - count
        progress_line = render(
            f":target: <b>{remaining}</b> more referral(s) to unlock <b>${MILESTONES[next_milestone]}</b>"
        )
    else:
        progress_line = render(":crown: You've hit every milestone — legendary!")

    tiers = "\n".join(f":dot2: {n} referrals → ${amt}" for n, amt in sorted(MILESTONES.items()))

    text = render(
        f":gift: <b>Invite friends to Kai!</b>\n\n"
        f":dot2: <b>Your link:</b>\n<code>{escape(link)}</code>\n\n"
        f":users: <b>Your referrals:</b> {count}\n"
        f"{progress_line}\n\n"
        f"<b>Milestones:</b>\n{tiers}"
    )
    await update.effective_message.reply_html(text)