"""Read-only housing/regular-payment view across wallets. No new charges or rules."""
from datetime import date,timedelta
from decimal import Decimal
from database.db import get_connection

def _money(n):
    return Decimal(str(n or 0)).quantize(Decimal("0.01"))

def _key(s):
    return " ".join((s or "").casefold().split())

def next_due(rule,today):
    day=int(rule["day_of_month"])
    if (rule.get("last_run") or "")[:7] == today.isoformat()[:7]:
        return date(today.year+(today.month==12),1 if today.month==12 else today.month+1,day)
    return date(today.year,today.month,day)

def payment_overview(user_id,start,end,today=None):
    today=today or date.today()
    with get_connection() as conn:
        rules=[dict(r) for r in conn.execute(
            "SELECT id,title,amount,kind,day_of_month,last_run FROM recurring_payments WHERE user_id=? AND active=1 ORDER BY day_of_month,id",(user_id,)).fetchall()]
        rows=[dict(r) for r in conn.execute("""SELECT t.id,t.kind,t.amount,t.description,t.created_at,
           COALESCE(w.source,'main') wallet FROM transactions t LEFT JOIN wallet_entries w
           ON w.transaction_id=t.id AND w.user_id=t.user_id
           WHERE t.user_id=? AND t.created_at>=? AND t.created_at<?
             AND t.kind IN ('rent','recurring','expense','wallet_expense') ORDER BY t.id DESC""",
             (user_id,(min(start,today)-timedelta(days=120)).isoformat(),end.isoformat())).fetchall()]
        names={"main":"Основной","savings":"Накопления"}
        names.update({"account:"+str(a["id"]):a["name"] for a in conn.execute("SELECT id,name FROM extra_accounts WHERE user_id=?",(user_id,)).fetchall()})
    rent_titles={_key(r["title"]) for r in rules if r["kind"]=="rent"}
    def is_housing(r):return r["kind"]=="rent" or "квартир" in _key(r["description"]) or _key(r["description"]) in rent_titles
    def in_period(r):return start.isoformat()<=r["created_at"][:10]<end.isoformat()
    def entry(r):
        return {"title":r["description"],"amount":float(_money(r["amount"])),"date":r["created_at"][:10],"wallet":names.get(r["wallet"],"Другой счёт")}
    def total(entries):return float(sum((_money(r["amount"]) for r in entries),Decimal(0)))
    housing=[entry(r) for r in rows if in_period(r) and is_housing(r)]
    other=[entry(r) for r in rows if in_period(r) and not is_housing(r) and (r["kind"]=="recurring" or _key(r["description"]) in {"дом и связь","интернет","связь","телефон","жкх","коммуналка"})]
    prior_housing=next((entry(r) for r in rows if is_housing(r) and _money(r["amount"])>0),None)
    upcoming=[]
    for rule in rules:
        due=next_due(rule,today)
        # Exact title and actual recorded expense. A last_run marker alone isn't proof of spending.
        last=next((entry(r) for r in rows if _key(r["description"])==_key(rule["title"]) and _money(r["amount"])>0),None)
        upcoming.append({"title":rule["title"],"amount":float(_money(rule["amount"])),"due":due.isoformat(),
                         "overdue":due<today,"in_period":start<=due<end,"last":last,"kind":rule["kind"]})
    upcoming.sort(key=lambda i:i["due"])
    today_total=total([r for r in rows if r["created_at"][:10]==today.isoformat()])
    return {"today_total":today_total,"housing":housing,"housing_total":total(housing),"last_housing":prior_housing,
            "other_paid":other,"paid_total":float(_money(total(housing))+_money(total(other))),
            "upcoming":upcoming}
