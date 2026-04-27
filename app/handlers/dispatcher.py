"""Central text-message dispatcher.

Routes plain text messages based on the conversation state stored in
context.user_data["state"].
"""
from __future__ import annotations

from telegram import Update
from telegram.ext import ContextTypes

from ..utils import is_admin
from . import admin as admin_h
from . import user as user_h


async def text_dispatcher(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    state: str = context.user_data.get("state", "") if context.user_data else ""
    if not state:
        # No active flow: just hint the menu.
        await update.message.reply_text("Dùng /start để mở menu.")
        return

    # Buy flow (user)
    if state == "buy:quantity":
        await user_h.handle_buy_quantity(update, context)
        return

    # Admin flows - require admin again to be safe.
    if state.startswith("addp:"):
        if not is_admin(update.effective_user.id):
            return
        await admin_h.handle_add_product_wizard(update, context)
        return

    if state.startswith(("edit_name:", "edit_desc:", "edit_price:", "edit_max:", "add_stock:")):
        if not is_admin(update.effective_user.id):
            return
        await admin_h.handle_edit_product(update, context)
        return

    if state == "addcat:name" or state.startswith("renamecat:"):
        if not is_admin(update.effective_user.id):
            return
        await admin_h.handle_category_text(update, context)
        return

    if state.startswith(("add_bal:", "sub_bal:")):
        if not is_admin(update.effective_user.id):
            return
        await admin_h.handle_admin_user_balance_text(update, context)
        return

    # Unknown state - reset.
    context.user_data.clear()
    await update.message.reply_text("Đã hủy thao tác trước đó. Dùng /start để mở menu.")

