from __future__ import annotations

import time
from html import escape

from telegram import Update
from telegram.constants import ChatType
from telegram.ext import ContextTypes

from kai.core.database import store
from kai.utils.brain import brain
from kai.utils.premium import render

SHAYARI_COOLDOWN = 5 * 60  # 5 minutes — prevent spam/AI cost abuse


def _fmt_cooldown(seconds_left: int) -> str:
    h, m = divmod(int(seconds_left) // 60, 60)
    return f"{h}h {m}m" if h else f"{m}m"


async def shayari(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat

    if not msg.reply_to_message or not msg.reply_to_message.from_user:
        await msg.reply_html(render("Reply to someone's message with /shayari and Kai will write one for them :sparkle:"))
        return
    target = msg.reply_to_message.from_user

    if target.is_bot:
        await msg.reply_html(render("Kai doesn't write shayari for bots :dot2:"))
        return

    now = time.time()
    cd_scope = chat.id if chat.type in (ChatType.GROUP, ChatType.SUPERGROUP) else user.id
    last = await store.get_cooldown(cd_scope, user.id, "shayari")
    if last and (now - last) < SHAYARI_COOLDOWN:
        remaining = SHAYARI_COOLDOWN - (now - last)
        await msg.reply_html(render(f"Kai's still finding the right words :sweat: try again in {_fmt_cooldown(remaining)}."))
        return
    await store.set_cooldown(cd_scope, user.id, "shayari", now)

    about_self = target.id == user.id
    if about_self:
        instruction = (
            f"Write one short, sweet, respectful 2-line poem in ENGLISH "
            f"about {user.first_name} themselves, warm and uplifting. PG only."
        )
    else:
        instruction = (
            f"Write one short, sweet, respectful 2-line poem in ENGLISH, "
            f"as if {user.first_name} is expressing warm feelings about {target.first_name}. PG only, never explicit."
        )

    line = await brain.generate_line(instruction, max_tokens=90)

    await msg.reply_html(render(f":sparkle: <i>{escape(line)}</i>"))