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
        f"🏠 Квартира: {money(rent)} ₽ <i>(отдельно)</i>\n"
        f"🏦 Накопления всего: {money(savings)} ₽"
        f"{goal_line}"
    )


def status(user_id: int, snapshot: dict | None = None) -> str:
    snapshot = snapshot or get_status_snapshot(user_id)
    from database.ledger_view import ledger_view
    from services.analytics import financial_radar
    from database.repository import list_recurring_payments
    v = ledger_view(user_id)
    available, savings = snapshot["remaining"], snapshot["savings"]
    accounts = v.get("accounts", [])
    total = available + savings + sum(float(a["balance"]) for a in accounts)
    radar = financial_radar(user_id, available, [dict(r) for r in list_recurring_payments(user_id)],
                            target_balance=snapshot["target_balance"], period=(snapshot["start"],snapshot["end"]))
    lines = ["💳 <b>ОСНОВНОЙ СЧЁТ</b>", f"<b>{money(available)} ₽</b>",
             "", f"🏦 Накопления: {money(savings)} ₽"]
    lines += [f"• {escape(a['name'])}: {money(a['balance'])} ₽" for a in accounts]
    lines += [f"Всего на счетах: <b>{money(total)} ₽</b>", "",
              f"📅 {snapshot['start']:%d.%m}–{(snapshot['end']-timedelta(days=1)):%d.%m.%Y}",
              f"Можно потратить сегодня: <b>{money(radar['safe_today'])} ₽</b>"]
    if v.get("verified") and abs(v["available"]-available)<0.005:
        lines += ["", f"↪ Остаток на начало: {money(v['opening'])} ₽",
                  f"Доход после удержаний: +{money(v['net'])} ₽",
                  f"Расходы с основного: −{money(v['purchases']+v['rent']+v['recurring'])} ₽",
                  f"Переводы с основного (нетто): {money(-v['transfers']-v['saved'])} ₽"]
        last = v.get("last_income")
        if last:
            lines += ["", f"Последний доход · {escape(last['label'])} · {last['date'][8:10]}.{last['date'][5:7]}",
                      f"До поступления: <b>{money(last['before'])} ₽</b>",
                      f"После удержаний: +{money(last['net'])} ₽",
                      f"После зачисления: {money(last['after'])} ₽"]
    else:
        lines += ["", "⚠️ Расшифровка периода пока не сверена. Доступный баланс показан из базы."]
    return "\n".join(lines)


def detailed_status(user_id: int, snapshot: dict | None = None) -> str:
    snapshot = snapshot or get_status_snapshot(user_id)
    text = status_from_snapshot(snapshot)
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
