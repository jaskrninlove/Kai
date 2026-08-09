from __future__ import annotations

from telegram import Update
from telegram.ext import ContextTypes

from kai.utils.help_content import render_help_page
from kai.utils.keyboards import help_keyboard


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text, total = render_help_page(1)
    await update.effective_message.reply_html(text, reply_markup=help_keyboard(1, total))