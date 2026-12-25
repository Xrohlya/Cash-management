"""One-message Telegram-native operation wizard; no Mini App/Render dependency."""
import re
import time
from uuid import uuid4
from html import escape
from aiogram import F, Router
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, CallbackQuery, Message
from bot.routes.common import pending, clear_pending, set_pending, answer_callback
from bot.interface import edit_interface, send_transient, update_status, delete_user_message
from database.repository import get_status_snapshot, list_extra_accounts, list_income_sources, add_income, add_income_from_source, add_rent
from database.wallets import amount_value, spend, transfer
from services.categories import normalize_new_expense_category
from services.formatting import money

router=Router(name="quick_operations")
TTL=300
AMOUNT=r"(?:[0-9]{1,3}(?:[ \u00a0\u202f][0-9]{3})+|[0-9]+)(?:[.,][0-9]{1,2})?"

def parse_input(text,expense=False):
    pattern=rf"^\s*({AMOUNT})(?:\s*₽)?"+(r"(?:\s+([^\n]+))?" if expense else "")+r"\s*$"
    result=re.fullmatch(pattern,text)
    if not result:raise ValueError("Введи сумму, например 350,50." if not expense else "Введи сумму и категорию: 350 магазин.")
    amount=amount_value(float(re.sub(r"\s","",result[1]).replace(",",".")))
    category=normalize_new_expense_category((result[2] or "Разное")[:255]) if expense else None
    return amount,category

def wallets(user_id):
    snap=get_status_snapshot(user_id)
    return {"main":("Основной",float(snap["remaining"])),"savings":("Накопления",float(snap["savings"])),
            **{"account:"+str(a["id"]):(a["name"],float(a["balance"])) for a in list_extra_accounts(user_id)}}

def button(item,action,label,style=None):
    opts={"style":style} if style else {}
    return InlineKeyboardButton(text=label[:64],callback_data=f"q:{item['token']}:{action}",**opts)

def markup(item,rows=()):
    return InlineKeyboardMarkup(inline_keyboard=[*rows,[button(item,"cancel","Отмена")]])

def wallet_buttons(item,action,exclude=None):
    return [[button(item,f"{action}:{k}",f"{name} · {money(balance)} ₽","primary" if k==item.get("wallet") else None)]
            for k,(name,balance) in item["wallets"].items() if k!=exclude]

def expense_rows(item):
    return wallet_buttons(item,"wallet")+[[button(item,"category:rent","Квартира"),button(item,"category:internet","Интернет")]]
def expense_prompt(item):
    name,balance=item["wallets"][item["wallet"]]
    prompt=f"Введи сумму для категории <b>{escape(item['preset'])}</b>." if item.get("preset") else "Напиши сумму и категорию: <code>350 магазин</code>."
    return (f"💸 <b>НОВЫЙ РАСХОД</b>\n\nСчёт: <b>{escape(name)}</b> · {money(balance)} ₽\n"
            f"{prompt}\n"
            "Или выбери другой счёт. Пока ничего не списано.")

def is_quick_text(message):
    item=pending.get(message.from_user.id)
    return bool(item and item.get("kind")=="quick_operation" and message.text and not message.text.startswith("/"))

@router.callback_query(F.data.in_({"quick:expense","quick:income","quick:transfer"}))
async def start_quick(callback:CallbackQuery):
    user_id=callback.from_user.id
    action=callback.data.split(":")[1]
    token=uuid4().hex[:12]
    set_pending(user_id,"quick_operation",token=token,expires=time.monotonic()+TTL,action=action,step="choose",wallets=wallets(user_id))
    item=pending[user_id]
    if action=="expense":
        item.update(wallet="main",step="amount")
        await edit_interface(callback,expense_prompt(item),reply_markup=markup(item,expense_rows(item)))
    elif action=="transfer":
        item["step"]="source"
        await edit_interface(callback,"↔ <b>ПЕРЕВОД</b>\n\nС какого счёта перевести?",reply_markup=markup(item,wallet_buttons(item,"from")))
    else:
        item["sources"]={str(r["id"]):(r["name"],float(r["withholding_percent"])) for r in list_income_sources(user_id) if r["active"]}
        item["sources"]["0"]=("Без источника",0.0)
        rows=[[button(item,f"income:{sid}",f"{name} · {percent:g}%")] for sid,(name,percent) in item["sources"].items()]
        await edit_interface(callback,"💰 <b>НОВЫЙ ДОХОД</b>\n\nВыбери источник и процент удержания.",reply_markup=markup(item,rows))

@router.callback_query(F.data.startswith("q:"))
async def quick_callback(callback:CallbackQuery):
    user_id=callback.from_user.id
    item=pending.get(user_id)
    parts=callback.data.split(":",3)
    if not item or item.get("kind")!="quick_operation" or len(parts)<3 or item["token"]!=parts[1]:
        await answer_callback(callback,"Экран устарел. Открой новую операцию.",show_alert=True)
        return
    if item["expires"]<time.monotonic() and not item.get("uncertain"):
        clear_pending(user_id)
        await edit_interface(callback,"Операция устарела. Ничего не добавлено; проверь историю при необходимости.")
        return
    action=parts[2];arg=parts[3] if len(parts)==4 else ""
    if action=="cancel":
        clear_pending(user_id);await update_status(callback,user_id);return
    if action=="wallet" and item["action"]=="expense" and item["step"]=="amount" and arg in item["wallets"]:
        item["wallet"]=arg
        await edit_interface(callback,expense_prompt(item),reply_markup=markup(item,expense_rows(item)));return
    if action=="category" and item["action"]=="expense" and item["step"]=="amount" and arg in ("rent","internet"):
        item["preset"]={"rent":"Квартира","internet":"Интернет"}[arg]
        await edit_interface(callback,expense_prompt(item),reply_markup=markup(item,expense_rows(item)));return
    if action=="from" and item["action"]=="transfer" and item["step"]=="source" and arg in item["wallets"]:
        item.update(source=arg,step="destination")
        await edit_interface(callback,f"↔ Со счёта <b>{escape(item['wallets'][arg][0])}</b>\n\nНа какой счёт перевести?",reply_markup=markup(item,wallet_buttons(item,"to",arg)));return
    if action=="to" and item["action"]=="transfer" and item["step"]=="destination" and arg in item["wallets"] and arg!=item["source"]:
        item.update(destination=arg,step="amount")
        await edit_interface(callback,f"↔ <b>{escape(item['wallets'][item['source']][0])} → {escape(item['wallets'][arg][0])}</b>\n\nНапиши сумму перевода, например <code>1000</code>.",reply_markup=markup(item));return
    if action=="income" and item["action"]=="income" and item["step"]=="choose" and arg in item["sources"]:
        name,percent=item["sources"][arg];item.update(source_id=arg,step="amount")
        await edit_interface(callback,f"💰 <b>{escape(name)}</b> · удержание {percent:g}%\n\nНапиши начисленную сумму.",reply_markup=markup(item));return
    if action!="confirm" or item["step"]!="confirm" or item.get("committing"):
        return
    item["committing"]=True
    request_id="quick:"+str(user_id)+":"+item["token"]
    try:
        if item["action"]=="expense":
            if item["wallet"]=="main" and item["category"]=="Квартира":
                if not add_rent(user_id,item["amount"],request_id=request_id):
                    raise ValueError("Недостаточно денег на основном счёте")
            else:
                spend(user_id,item["wallet"],item["amount"],item["category"],request_id,expected_wallet_name=item["wallets"][item["wallet"]][0])
        elif item["action"]=="transfer":
            transfer(user_id,item["source"],item["destination"],item["amount"],request_id)
        elif item["source_id"]=="0":
            add_income(user_id,item["amount"],0,request_id=request_id)
        else:
            name,percent=item["sources"][item["source_id"]]
            add_income_from_source(user_id,item["amount"],int(item["source_id"]),name,request_id=request_id,expected_source=(name,percent))
    except ValueError as exc:
        item["committing"]=False
        await edit_interface(callback,"⚠️ Операция не подтверждена: "+escape(str(exc))+"\nНачни заново.",reply_markup=markup(item));return
    except Exception:
        item["committing"]=False
        item["uncertain"]=True
        # The commit can be uncertain if the database response was lost. Same
        # button keeps the same request ID, so a retry can't debit twice.
        await edit_interface(callback,"⚠️ Нет подтверждения от базы. Проверь историю или повтори тем же подтверждением.",reply_markup=markup(item,[[button(item,"confirm","Проверить / повторить","success")]]));return
    clear_pending(user_id)
    await update_status(callback,user_id)

@router.message(F.text,is_quick_text)
async def quick_amount(message:Message):
    user_id=message.from_user.id
    item=pending.get(user_id)
    if not item or item.get("kind")!="quick_operation":return
    if item["expires"]<time.monotonic():
        clear_pending(user_id)
        await delete_user_message(message)
        await send_transient(message,"Операция устарела. Ничего не добавлено. Нажми нужную кнопку снова.");return
    if item["step"]!="amount":
        await delete_user_message(message)
        if item["step"]=="confirm": rows=[[button(item,"confirm","Подтвердить","success")]]
        elif item["step"]=="source": rows=wallet_buttons(item,"from")
        elif item["step"]=="destination": rows=wallet_buttons(item,"to",item["source"])
        elif item["action"]=="income" and item["step"]=="choose":
            rows=[[button(item,f"income:{sid}",f"{name} · {percent:g}%")] for sid,(name,percent) in item["sources"].items()]
        else: rows=[]
        await send_transient(message,"Сначала сделай выбор кнопкой или нажми «Отмена».",reply_markup=markup(item,rows));return
    try:
        amount,category=parse_input(message.text,item["action"]=="expense" and not item.get("preset"))
        if item.get("preset"):category=item["preset"]
    except ValueError as exc:
        await delete_user_message(message)
        await send_transient(message,escape(str(exc)),reply_markup=markup(item,expense_rows(item) if item["action"]=="expense" else []));return
    item.update(amount=amount,category=category,step="confirm")
    if item["action"]=="expense":
        name=item["wallets"][item["wallet"]][0]
        text=f"💸 <b>ПОДТВЕРДИТЬ РАСХОД</b>\n\nСумма: <b>{money(amount)} ₽</b>\nСчёт: {escape(name)}\nКатегория: {escape(category)}"
    elif item["action"]=="transfer":
        text=f"↔ <b>ПОДТВЕРДИТЬ ПЕРЕВОД</b>\n\n{escape(item['wallets'][item['source']][0])} → {escape(item['wallets'][item['destination']][0])}\nСумма: <b>{money(amount)} ₽</b>"
    else:
        name,percent=item["sources"][item["source_id"]]
        fee=round(amount*percent/100,2)
        text=f"💰 <b>ПОДТВЕРДИТЬ ДОХОД</b>\n\n{escape(name)}\nНачислено: {money(amount)} ₽\nУдержание {percent:g}%: {money(fee)} ₽\nНа основной: <b>{money(amount-fee)} ₽</b>"
    await delete_user_message(message)
    await send_transient(message,text+"\n\nПока деньги не изменены.",reply_markup=markup(item,[[button(item,"confirm","Подтвердить","success")]]))
