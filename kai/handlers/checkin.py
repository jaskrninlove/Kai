from __future__ import annotations

from telegram import Update
from telegram.ext import ContextTypes

from kai.core.database import store
from kai.core.locals import t
from kai.utils.premium import render

BASE_REWARD = 10
STREAK_BONUS_PER_DAY = 2
MAX_STREAK_BONUS = 40


async def checkin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user:
        return

    result = await store.do_checkin(user.id)

    if result["status"] == "already":
        await update.effective_message.reply_html(t("checkin.already"))
        return

    reward = BASE_REWARD + min(result["streak"] * STREAK_BONUS_PER_DAY, MAX_STREAK_BONUS)
    balance = await store.add_coins(user.id, reward, name=user.first_name)

    if result["is_record"]:
        line = t("checkin.new_record", streak=result["streak"])
    else:
        line = t("checkin.success", streak=result["streak"])

    reward_line = t("checkin.reward", amount=reward, balance=balance)

    title = t("checkin.title")
    await update.effective_message.reply_html(
        render(f"<b>{title}</b>\n\n{line}\n{reward_line}")
    )