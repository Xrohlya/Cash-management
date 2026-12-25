from datetime import date, timedelta
from html import escape
from services.formatting import money
from database.repository import (
    get_month,
    financial_period_end,
    get_status_snapshot,
    list_income_sources,
)


def days_left_in_month(user_id: int):
    today = date.today()
    return max(0, (financial_period_end(user_id, today) - today).days)


def available_budget(user_id: int) -> float:
    month = get_month(user_id)
    return float(month["budget"]) - float(month["spent"]) - float(month["rent"]) - float(month["saved"])


def daily_limit(user_id: int):
    remaining = available_budget(user_id)
    days = days_left_in_month(user_id)
    return remaining / days if days else remaining


def status_from_snapshot(snapshot: dict) -> str:
    savings = snapshot["savings"]
    budget = snapshot["budget"]
    spent = snapshot["spent"]
    recurring = snapshot["recurring"]
    rent = snapshot["rent"]
    remaining = snapshot["remaining"]
    days = snapshot["days_left"]
    spent_today = snapshot["spent_today"]
    start = snapshot["start"]
    end = snapshot["end"]
    goal = snapshot["goal"]
    goal_line = ""
    if goal:
        target = float(goal["target"])
        target_date = date.fromisoformat(goal["target_date"])
        need = max(0, target - savings)
        days_to_goal = max(1, (target_date - date.today()).days)
        goal_line = f"\n🎯 Цель: {money(target)} ₽ к {target_date:%d.%m.%Y}\n   Осталось накопить: {money(need)} ₽ · {money(need/days_to_goal)} ₽/день"
    return (
        "💰 <b>МОЙ БЮДЖЕТ</b>\n\n"
        f"📅 Финансовый месяц: <b>{start:%d.%m.%Y} — {(end - timedelta(days=1)):%d.%m.%Y}</b>\n"
        f"💳 Доступно: <b>{money(remaining)} ₽</b>\n"
        f"📅 Дней осталось: <b>{days}</b>\n"
        f"💸 Потрачено сегодня: <b>{money(spent_today)} ₽</b>\n"
        "\n"
        f"↪ Входящий остаток: {money(snapshot.get('opening_balance', 0))} ₽ <i>(не доход)</i>\n"
        f"💰 Доход после удержаний: {money(budget - snapshot.get('opening_balance', 0))} ₽\n"
        f"💸 Потрачено: {money(spent)} ₽\n"
        f"🔁 Регулярные платежи: {money(recurring)} ₽ <i>(отдельно)</i>\n"
        f"🏠 Квартира с основного: {money(rent)} ₽ <i>(отдельно)</i>\n"
        f"🏦 Накопления всего: {money(savings)} ₽"
        f"{goal_line}"
    )


def _short_day(value):
    return value[8:10]+"."+value[5:7]

def _safe_label(value,limit=82):
    return escape(str(value or "")[:limit])

def _expand(lines):
    # Telegram displays the first lines with a native expand/collapse arrow.
    return "<blockquote expandable>"+"\n".join(lines)+"</blockquote>"

def render_payment_lines(payment, detail=False):
    lines=[]
    if payment["housing"]:
        rows=payment["housing"]
        lines.append(f"🏠 Квартира: <b>{money(payment['housing_total'])} ₽</b> · учтено")
        if len(rows)==1:
            lines.append(f"    {_short_day(rows[0]['date'])} · {_safe_label(rows[0]['wallet'])}")
        else:
            lines.append(f"    {len(rows)} записей за период")
    else:
        lines.append("🏠 Квартира: нет записи за период")
        if payment["last_housing"]:
            last=payment["last_housing"]
            lines.append(f"    Последняя: {_short_day(last['date'])} · {money(last['amount'])} ₽")
    for row in payment["upcoming"][:6 if detail else 3]:
        label = "⚠️ Срок наступил" if row["overdue"] else "🗓 План"
        lines.append(f"{label} {_safe_label(row['title'])}: <b>{money(row['amount'])} ₽</b> · {_short_day(row['due'])}")
        if row["last"]:
            last=row["last"]
            lines.append(f"    Последний учёт: {_short_day(last['date'])} · {money(last['amount'])} ₽")
    if len(payment["upcoming"])>(6 if detail else 3):
        lines.append("    Другие платежи — в разделе «Платежи» или Mini App")
    if payment["other_paid"]:
        lines += [f"• {_safe_label(r['title'])} · {money(r['amount'])} ₽ · {_short_day(r['date'])}" for r in payment["other_paid"][:5 if detail else 2]]
    if not payment["upcoming"]:
        lines.append("Регулярные правила пока не настроены.")
    lines.append(f"Учтено обязательных платежей: <b>{money(payment['paid_total'])} ₽</b>")
    return lines

def status(user_id: int, snapshot: dict | None = None) -> str:
    snapshot = snapshot or get_status_snapshot(user_id)
    from database.ledger_view import ledger_view
    from database.payment_overview import payment_overview
    from services.analytics import financial_radar, current_period_stats
    from database.repository import list_recurring_payments
    v=ledger_view(user_id)
    available,savings=snapshot["remaining"],snapshot["savings"]
    accounts=v.get("accounts",[])
    total=available+savings+sum(float(a["balance"]) for a in accounts)
    recurring=[dict(r) for r in list_recurring_payments(user_id)]
    radar=financial_radar(user_id,available,recurring,target_balance=snapshot["target_balance"],period=(snapshot["start"],snapshot["end"]))
    p=payment_overview(user_id,snapshot["start"],snapshot["end"])
    lines=["💳 <b>МОЙ БЮДЖЕТ</b>",
           f"📅 {snapshot['start']:%d.%m} — {(snapshot['end']-timedelta(days=1)):%d.%m.%Y} · {snapshot['days_left']} дн.",
           "", "Доступно на основном",f"<b>{money(available)} ₽</b>",
           f"Сегодня можно: <b>{money(radar['safe_today'])} ₽</b> · с основного потрачено {money(snapshot['spent_today'])} ₽",
           "", "💼 <b>МОИ СЧЕТА</b>",f"🏦 Накопления · {money(savings)} ₽"]
    lines += [f"• {_safe_label(a['name'])} · {money(a['balance'])} ₽" for a in accounts]
    lines += [f"Всего на счетах: <b>{money(total)} ₽</b>","",
              "🏠 <b>ОБЯЗАТЕЛЬНЫЕ ПЛАТЕЖИ</b>",
              *render_payment_lines(p)]
    if v.get("verified") and abs(v["available"]-available)<0.005:
        lines += ["","📊 <b>ДВИЖЕНИЕ ПО ОСНОВНОМУ</b>"]
        details=[f"↪ Входящий остаток: {money(v['opening'])} ₽",
                 f"Доход после удержаний: +{money(v['net'])} ₽",
                 f"Расходы: −{money(v['purchases'])} ₽",
                 f"Квартира с основного: −{money(v['rent'])} ₽",
                 f"Регулярные с основного: −{money(v['recurring'])} ₽",
                 f"В накопления отдельно: −{money(v['saved'])} ₽",
                 f"Другие переводы (нетто): {money(-v['transfers'])} ₽",
                 f"Остаток: <b>{money(available)} ₽</b>"]
        lines.append(_expand(details))
        last=v.get("last_income")
        if last:
            lines += ["","💰 <b>ПОСЛЕДНЕЕ ПОСТУПЛЕНИЕ</b>",
                      f"{_safe_label(last['label'])} · {_short_day(last['date'])}",
                      f"До поступления: <b>{money(last['before'])} ₽</b>",
                      f"На счёт: <b>+{money(last['net'])} ₽</b>",
                      _expand([f"Начислено: {money(last['gross'])} ₽",f"Удержание: −{money(last['withheld'])} ₽",
                               f"После зачисления: {money(last['after'])} ₽"])]
    else:
        lines += ["","⚠️ Расшифровка периода пока не сверена. Текущий баланс из базы."]
    stats=current_period_stats(user_id)
    categories=sorted(stats["categories"].items(),key=lambda x:-x[1])[:7]
    # The analytics service includes wallet purchases; rent and recurring are separate.
    all_spending=stats["expenses"]+stats["rent"]+stats["recurring"]
    lines += ["","🧾 <b>РАСХОДЫ СО ВСЕХ СЧЕТОВ</b>",f"За период: <b>{money(all_spending)} ₽</b>"]
    if categories:
        top=[f"{_safe_label(name)} · {money(amount)} ₽" for name,amount in categories]
        if stats["rent"]:top.append(f"Квартира (отдельный учёт) · {money(stats['rent'])} ₽")
        if stats["recurring"]:top.append(f"Регулярные · {money(stats['recurring'])} ₽")
        lines.append(_expand(top))
    lines += ["","🧭 <b>ФИНАНСОВЫЙ РАДАР</b>",f"Резерв платежей: {money(radar['reserved'])} ₽",
              _safe_label(radar["explanation"]["title"],160),
              _expand([_safe_label(radar["explanation"][key],250) for key in ("pace","guidance","notice") if radar["explanation"].get(key)])]
    sources=[r for r in list_income_sources(user_id) if int(r["active"])]
    if sources:
        lines += ["","💼 <b>ИСТОЧНИКИ ДОХОДА</b>",_expand([f"{_safe_label(r['name'])} · {money(r['gross_total'])} ₽ · Удержано: {money(r['withheld_total'])} ₽ · {float(r['withholding_percent']):g}%" for r in sources[:4]])]
    text="\n".join(lines)
    # A user with many long names must not lose their status card to Telegram's 4096 limit.
    if len(text)>3800:
        return "\n".join(lines[:next(i for i,l in enumerate(lines) if l=="🧾 <b>РАСХОДЫ СО ВСЕХ СЧЕТОВ</b>")])+"\n\nПодробнее — в меню и Mini App."
    return text

def payments_status(user_id):
    from database.payment_overview import payment_overview
    snapshot=get_status_snapshot(user_id)
    data=payment_overview(user_id,snapshot["start"],snapshot["end"])
    return "\n".join(["🏠 <b>ОБЯЗАТЕЛЬНЫЕ ПЛАТЕЖИ</b>","",*render_payment_lines(data,detail=True),
                     "","<i>Учёт основан на записях в боте. План не означает фактическую оплату.</i>",
                     "Настроить сумму и дату: Mini App → Планы → Регулярные платежи."])


def detailed_status(user_id: int, snapshot: dict | None = None) -> str:
    snapshot = snapshot or get_status_snapshot(user_id)
    text = status_from_snapshot(snapshot)
    from database.payment_overview import payment_overview
    text += "\n\n🏠 <b>ПЛАТЕЖИ СО ВСЕХ СЧЕТОВ</b>\n"+"\n".join(render_payment_lines(payment_overview(user_id,snapshot["start"],snapshot["end"]),detail=True))
    from services.analytics import financial_radar
    from database.repository import list_recurring_payments

    radar = financial_radar(
        user_id,
        snapshot["remaining"],
        [dict(row) for row in list_recurring_payments(user_id)],
        target_balance=snapshot["target_balance"],
        period=(snapshot["start"], snapshot["end"]),
    )
    text += (
        "\n\n🧭 <b>ФИНАНСОВЫЙ РАДАР</b>\n"
        f"Можно потратить сегодня: <b>{money(radar['safe_today'])} ₽</b>\n\n"
        f"<b>{escape(radar['explanation']['title'])}</b>\n"
        f"{escape(radar['explanation']['pace'])}\n"
        f"{escape(radar['explanation']['guidance'])}\n"
        f"{escape(radar['explanation']['target_gap'])}\n"
        f"<i>{escape(radar['explanation']['notice'])}</i>"
    )
    sources = [source for source in list_income_sources(user_id) if int(source["active"])]
    if not sources:
        return text
    lines = ["", "", "💼 <b>ИСТОЧНИКИ ДОХОДА</b>"]
    for source in sources:
        lines.append(
            f"• {escape(source['name'])} — <b>{money(source['gross_total'])} ₽</b> за месяц · удержание "
            f"<b>{float(source['withholding_percent']):g}%</b>\n"
            f"  Чистый доход: <b>{money(float(source['gross_total']) - float(source['withheld_total']))} ₽</b>"
        )
    return text + "\n".join(lines)
