"""Private voice input with expiring, user-bound financial confirmation."""
import asyncio
import logging
import tempfile
import time
from html import escape
from pathlib import Path
from uuid import uuid4

from aiogram import F, Router
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from bot.interface import delete_user_message, edit_interface, send_transient, update_status
from bot.routes.common import pending, set_pending, clear_pending
from database.repository import add_expense, add_income, add_income_from_source, list_income_sources
from database.accounts import list_extra_accounts
from database.wallets import spend
from services.formatting import money
from services.text_matching import normalized
from services.voice_operation import parse_voice_operation
from services.voice_transcription import MAX_BYTES, MAX_DURATION, VoiceError, local_tools, transcribe

router = Router(name="voice")
_processing = False


def prepare_operation(user_id, text):
    operation = parse_voice_operation(text, list_extra_accounts(user_id))
    operation["source"] = None
    if operation["kind"] == "income" and operation["source_hint"]:
        sources = list_income_sources(user_id)
        matches = [s for s in sources if int(s["active"]) and normalized(s["name"]) == normalized(operation["source_hint"])]
        if len(matches) != 1:
            raise VoiceError("Не узнал источник дохода. Напиши доход текстом с точным названием источника; пока ничего не зачислено.")
        source = matches[0]
        operation["source"] = (int(source["id"]), source["name"], float(source["withholding_percent"]))
    return operation


@router.message(F.voice)
async def receive_voice(message):
    global _processing
    voice = message.voice
    if voice.duration > MAX_DURATION or not voice.file_size or voice.file_size > MAX_BYTES:
        await send_transient(message, "Запиши одну операцию голосом до 60 секунд (до 5 МБ).")
        return
    if _processing:
        await send_transient(message, "Сейчас распознаётся другая запись. Подожди немного и отправь голосовое ещё раз.")
        return
    user_id = message.from_user.id
    token = uuid4().hex[:12]
    _processing = True
    set_pending(user_id, "voice_loading", token=token)
    try:
        local_tools()
        await send_transient(message, "🎙 Распознаю запись… Деньги пока не изменяются.")
        with tempfile.TemporaryDirectory(prefix="cash-voice-") as folder:
            audio = Path(folder) / "voice.ogg"
            await message.bot.download(voice, destination=audio, timeout=30)
            if audio.stat().st_size > MAX_BYTES:
                raise VoiceError("Слишком большая запись. Отправь короткое голосовое.")
            text = await transcribe(audio)
        operation = await asyncio.to_thread(prepare_operation, user_id, text)
        current = pending.get(user_id)
        if not current or current.get("token") != token:
            return  # Cancel/new text while recognition was running.
        set_pending(user_id, "voice_operation", token=token, expires=time.monotonic() + 300,
                    operation=operation)
        source = operation["source"]
        lines = ["🎙 <b>Проверь распознавание</b>", f"«{escape(text)}»", "",
                 f"{'Доход' if operation['kind'] == 'income' else 'Расход'}: <b>{money(operation['amount'])} ₽</b>",
                 f"Счёт: <b>{escape(operation.get('wallet_label', 'Основной'))}</b> · сегодня"]
        if operation["kind"] == "expense":
            lines.append(f"Категория: {escape(operation['description'])}")
            if operation.get("wallet", "main") != "main":
                lines.append(f"\n⚠️ Вы точно уверены? {money(operation['amount'])} ₽ будут списаны со счёта «{escape(operation['wallet_label'])}», а не с основного.")
        else:
            percent = source[2] if source else 0
            fee = round(operation["amount"] * percent / 100, 2)
            lines.extend([f"Источник: {escape(source[1]) if source else 'Без источника'}",
                          f"Удержание: {percent:g}% · {money(fee)} ₽",
                          f"На основной счёт: <b>{money(round(operation['amount'] - fee, 2))} ₽</b>"])
        lines.append("\nСохранить? Если распознано неверно — отмени и напиши текстом.")
        markup = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="✅ Сохранить", callback_data=f"voice_save:{token}"),
            InlineKeyboardButton(text="Отмена", callback_data="cancel"),
        ]])
        await delete_user_message(message)
        await send_transient(message, "\n".join(lines), reply_markup=markup)
    except (VoiceError, ValueError, TimeoutError, OSError) as exc:
        if pending.get(user_id, {}).get("token") == token:
            clear_pending(user_id)
            text = str(exc) if isinstance(exc, ValueError) else "Не удалось распознать запись. Попробуй ещё раз или напиши текстом."
            await send_transient(message, escape(text))
    except Exception:
        # Telegram/network/DB failures: do not log audio, transcript or credentials.
        logging.error("Voice input failed for user %s", user_id)
        if pending.get(user_id, {}).get("token") == token:
            clear_pending(user_id)
            await send_transient(message, "Голосовой ввод временно недоступен. Деньги не записаны. Напиши текстом.")
    finally:
        _processing = False


def save_operation(user_id, operation, token):
    request_id = f"voice:{user_id}:{token}"
    if operation["kind"] == "expense":
        if operation.get("wallet", "main") != "main":
            spend(user_id, operation["wallet"], operation["amount"], operation["description"],
                  request_id, expected_wallet_name=operation["wallet_label"])
            return
        if not add_expense(user_id, operation["amount"], operation["description"], request_id=request_id):
            raise ValueError("Недостаточно доступных средств. Операция не сохранена.")
    elif operation["source"]:
        source_id, name, percent = operation["source"]
        add_income_from_source(user_id, operation["amount"], source_id, name,
                               request_id=request_id, expected_source=(name, percent))
    else:
        add_income(user_id, operation["amount"], 0, request_id=request_id)


@router.callback_query(F.data.startswith("voice_save:"))
async def confirm_voice(callback):
    user_id = callback.from_user.id
    item = pending.get(user_id)
    if not item or item["kind"] != "voice_operation" or callback.data != f"voice_save:{item['token']}":
        return
    if time.monotonic() > item["expires"]:
        clear_pending(user_id)
        await edit_interface(callback, "Подтверждение устарело. Отправь операцию ещё раз.")
        return
    clear_pending(user_id)  # Consume before yielding: double taps cannot post twice.
    try:
        await asyncio.to_thread(save_operation, user_id, item["operation"], item["token"])
    except ValueError as exc:
        await edit_interface(callback, escape(str(exc)))
        return
    except Exception:
        logging.error("Voice operation save interrupted for user %s", user_id)
        # Same idempotency key is retained for uncertain commit/retry.
        if user_id not in pending:
            pending[user_id] = item
        await edit_interface(callback, "Не удалось подтвердить запись. Проверь историю и повтори ту же кнопку сохранения — двойного списания не будет.",
                             reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                                 InlineKeyboardButton(text="Повторить сохранение", callback_data=f"voice_save:{item['token']}"),
                                 InlineKeyboardButton(text="Отмена", callback_data="cancel")]]))
        return
    await update_status(callback, user_id)
