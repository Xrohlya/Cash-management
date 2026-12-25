from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from config.settings import WEBAPP_URL, versioned_webapp_url


def main_menu():
    rows = [
        [InlineKeyboardButton(text="− Расход",callback_data="quick:expense"),
         InlineKeyboardButton(text="+ Доход",style="success",callback_data="quick:income")],
        [InlineKeyboardButton(text="↔ Перевод",callback_data="quick:transfer"),
         InlineKeyboardButton(text="📋 История",callback_data="history")],
    ]
    if WEBAPP_URL:
        rows.append([InlineKeyboardButton(text="Открыть приложение",style="primary",web_app=WebAppInfo(url=versioned_webapp_url(WEBAPP_URL)))])
    rows.extend([[InlineKeyboardButton(text="📆 Сегодня", callback_data="today"), InlineKeyboardButton(text="↻ Обновить", callback_data="status")],
                 [InlineKeyboardButton(text="🏠 Платежи", callback_data="payments"), InlineKeyboardButton(text="Подробнее", callback_data="budget_details")], [InlineKeyboardButton(text="❓ Помощь", callback_data="help")]])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _section_menu(buttons):
    rows = [[button for button in row if button.text == "Открыть приложение"] for row in main_menu().inline_keyboard]
    rows = [row for row in rows if row]
    rows.append(buttons)
    rows.append([InlineKeyboardButton(text="‹ Бюджет", callback_data="status")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def help_menu():
    return _section_menu([InlineKeyboardButton(text="🧹 Очистить чат", callback_data="clear_chat")])


def history_menu():
    return _section_menu([
        InlineKeyboardButton(text="📄 PDF", callback_data="report"),
        InlineKeyboardButton(text="📊 Excel", callback_data="excel"),
    ])


def confirm_keyboard(confirm_data: str, cancel_data: str = "cancel"):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Подтвердить", style="success", callback_data=confirm_data),
        InlineKeyboardButton(text="❌ Отмена", callback_data=cancel_data),
    ]])
