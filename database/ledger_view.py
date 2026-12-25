"""Read-only, reconciled main-account timeline. Historical rows are not rewritten."""
from decimal import Decimal
from database import db
from database.db import get_connection
from database.periods import financial_period_start_for_day, financial_period_end_for_start

def cents(n):
    return Decimal(str(n or 0)).quantize(Decimal("0.01"))

def main_delta(row):
    n = cents(row["amount"])
    kind = row["kind"]
    if kind in ("income", "account_return"):
        return n
    if kind in ("expense", "mandatory", "recurring", "rent", "save", "account_transfer"):
        return -n
    if kind in ("wallet_expense", "wallet_transfer"):
        return Decimal(0)
    return None

def ledger_view(user_id):
    with get_connection() as conn:
        if db.DATABASE_URL:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        else:
            conn.execute("PRAGMA query_only=ON")
            conn.execute("BEGIN")
        user = conn.execute("SELECT financial_day,savings FROM users WHERE user_id=?", (user_id,)).fetchone()
        if not user:
            return {"verified": False, "balances": {}, "last_income": None}
        start = financial_period_start_for_day(int(user["financial_day"]))
        end = financial_period_end_for_start(start)
        month = conn.execute("SELECT budget,spent,rent,saved FROM months WHERE user_id=? AND month=?", (user_id,start.isoformat())).fetchone()
        opening = conn.execute("SELECT amount FROM period_openings WHERE user_id=? AND month=?", (user_id,start.isoformat())).fetchone()
        entries = [dict(r) for r in conn.execute("""SELECT t.id,t.created_at,t.kind,t.amount,t.description,t.income_source_id,
             w.operation wallet_operation,w.source wallet,w.destination destination
             FROM transactions t LEFT JOIN wallet_entries w ON w.transaction_id=t.id AND w.user_id=t.user_id
             WHERE t.user_id=? AND t.created_at>=? AND t.created_at<? ORDER BY t.id""",
             (user_id,start.isoformat(),end.isoformat())).fetchall()]
        accounts = [dict(r) for r in conn.execute("SELECT id,name,balance FROM extra_accounts WHERE user_id=? AND active=1 ORDER BY id",(user_id,)).fetchall()]
    result = {"verified": False, "balances": {}, "wallet_balances": {}, "last_income": None, "accounts": accounts, "savings": float(user["savings"])}
    if not month or not opening:
        return result
    balance = cents(opening["amount"])
    initial = balance
    actual = cents(month["budget"])-cents(month["spent"])-cents(month["rent"])-cents(month["saved"])
    timeline, last = {}, None
    gross = fee = purchases = transfers = recurring = rent = saved = Decimal(0)
    previous = None
    for row in entries:
        change = main_delta(row)
        if change is None:
            return result
        kind, amount = row["kind"], cents(row["amount"])
        if kind=="income":
            gross+=amount
            last={"id":row["id"],"date":row["created_at"][:10],"label":row["description"],"before":float(balance),"gross":float(amount),"withheld":0.0,"net":float(amount),"after":float(balance+amount)}
        elif kind=="mandatory":
            fee+=amount
            if (last and previous and previous["kind"]=="income" and previous["id"]==last["id"]
                and previous["created_at"]==row["created_at"] and previous["income_source_id"]==row["income_source_id"]):
                last["withheld"]=float(amount)
                last["net"]=float(cents(last["gross"])-amount)
                last["after"]=float(balance-amount)
        elif kind=="expense": purchases+=amount
        elif kind=="recurring": recurring+=amount
        elif kind=="rent": rent+=amount
        elif kind=="save": saved+=amount
        elif kind in ("account_transfer","account_return"): transfers-=change
        balance+=change
        timeline[row["id"]]=float(balance)
        previous=row
    # Do not display plausible-looking reconstructed figures in an unreconciled period.
    if balance!=actual:
        return result
    # Secondary wallet history is reconstructed backwards from the confirmed
    # current wallet balance; old unlinked transfers cannot prove extra-wallet history.
    secondary = {"savings":cents(user["savings"]), **{"account:"+str(a["id"]):cents(a["balance"]) for a in accounts}}
    names = {"savings":"Накопления", **{"account:"+str(a["id"]):a["name"] for a in accounts}}
    legacy = any(r["kind"] in ("account_transfer","account_return") and not r["wallet_operation"] for r in entries)
    if legacy:
        secondary={k:v for k,v in secondary.items() if k=="savings"}
    wallet_balances={}
    for row in reversed(entries):
        amount=cents(row["amount"])
        changes={}
        if row["wallet_operation"]=="transfer":
            changes[row["wallet"]]=-amount
            changes[row["destination"]]=amount
        elif row["kind"]=="save":changes["savings"]=amount
        elif row["wallet_operation"] in ("expense","refund"):
            changes[row["wallet"]]=-amount
        affected=[]
        for wallet, delta in changes.items():
            if wallet in secondary:
                affected.append({"wallet":wallet,"name":names[wallet],"balance":float(secondary[wallet])})
                secondary[wallet]-=delta
        if affected:wallet_balances[row["id"]]=affected
    result.update(verified=True,balances=timeline,wallet_balances=wallet_balances,last_income=last,opening=float(initial),available=float(actual),
                  gross=float(gross),withheld=float(fee),net=float(gross-fee),purchases=float(purchases),
                  transfers=float(transfers),saved=float(saved),rent=float(rent),recurring=float(recurring))
    return result

def annotate_history(user_id, rows, view=None):
    view = view if view is not None else ledger_view(user_id)
    balances = view["balances"]
    others = view.get("wallet_balances", {})
    return [{**dict(row),"main_balance_after":balances.get(row["id"]),"wallet_balances_after":others.get(row["id"],[])} for row in rows]
