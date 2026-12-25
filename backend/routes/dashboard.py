from datetime import date, timedelta
from fastapi import Depends, Query
from database.repository import list_recurring_payments, list_income_sources, list_extra_accounts, recent_transactions
from services.analytics import financial_radar
from database.wallets import refundable_expenses
from services.planning import planning_payload
from backend.auth import current_user
from backend.payloads import analytics_payload, state
from fastapi import APIRouter
from database.ledger_view import ledger_view, annotate_history
from database.payment_overview import payment_overview

router = APIRouter()


@router.get("/api/state")
def api_state(user_id: int = Depends(current_user)):
    return state(user_id)


@router.get("/api/dashboard")
def api_dashboard(user_id: int = Depends(current_user)):
    current_state = state(user_id)
    ledger = ledger_view(user_id)
    if ledger["verified"] and abs(ledger["available"]-current_state["available"])>=0.005:
        ledger.update(verified=False, balances={}, wallet_balances={}, last_income=None)
    recurring = [dict(row) for row in list_recurring_payments(user_id)]
    result = {
        "state": current_state,
        "transactions": annotate_history(user_id, recent_transactions(user_id, 100), ledger),
        "ledger": {k:v for k,v in ledger.items() if k not in ("balances","wallet_balances","accounts")},
        "analytics": analytics_payload(user_id),
        "radar": financial_radar(
            user_id,
            current_state["available"],
            recurring,
            target_balance=current_state["target_balance"],
            period=(
                date.fromisoformat(current_state["period_start"]),
                date.fromisoformat(current_state["period_end"]) + timedelta(days=1),
            ),
        ),
        "recurring": recurring,
        "income_sources": [dict(row) for row in list_income_sources(user_id)],
        "accounts": [dict(row) for row in list_extra_accounts(user_id)],
        "refundable_expenses": refundable_expenses(user_id),
    }
    result["payments"] = payment_overview(user_id,date.fromisoformat(current_state["period_start"]),date.fromisoformat(current_state["period_end"])+timedelta(days=1))
    result["planning"] = planning_payload(user_id, current_state, result["radar"], result["analytics"])
    return result


@router.get("/api/transactions")
def api_transactions(
    limit: int = Query(default=30, ge=1, le=100),
    user_id: int = Depends(current_user),
):
    return annotate_history(user_id, recent_transactions(user_id, limit))


@router.get("/api/analytics")
def api_analytics(user_id: int = Depends(current_user)):
    return analytics_payload(user_id)
