from datetime import timedelta
import unittest

from tests import test_pets as fixtures
from backend.payloads import analytics_payload
from database import db, repository
from database.wallets import spend, transfer, refund, refundable_expenses
from services.analytics import current_period_stats, financial_radar, comparison
from services.report import get_report_data
from services.weekly_summary import weekly_summary


class AllAccountStatisticsTests(unittest.TestCase):
    setUp = fixtures.PetWorldTests.setUp
    tearDown = fixtures.PetWorldTests.tearDown

    def test_all_accounts_share_statistics_without_reducing_main_budget_twice(self):
        repository.add_income(101, 10000, 0)
        repository.add_to_savings(101, 3000)
        repository.create_extra_account(101, "Отпуск")
        account_id = repository.list_extra_accounts(101)[0]["id"]
        wallet = f"account:{account_id}"
        transfer(101, "savings", wallet, 1000, "move")
        spend(101, "main", 100, "Кафе", "main")
        before = repository.get_status_snapshot(101)
        radar_before = financial_radar(101, before["remaining"], [])
        spend(101, wallet, 500, "Такси", "taxi")
        purchase = next(row for row in refundable_expenses(101) if row["wallet"] == wallet)
        refund(101, purchase["id"], 200, "refund")
        spend(101, "savings", 200, "Еда", "food")
        after = repository.get_status_snapshot(101)
        self.assertEqual(after["remaining"], before["remaining"])
        radar_after = financial_radar(101, after["remaining"], [])
        for field in ("safe_today", "projected_balance", "target_balance"):
            self.assertEqual(radar_after[field], radar_before[field])
        stats = current_period_stats(101)
        self.assertEqual(stats["expenses"], 600)
        self.assertEqual(stats["main_expenses"], 100)
        self.assertEqual(stats["remaining"], after["remaining"])
        self.assertEqual(stats["categories"], {"Кафе": 100, "Такси": 300, "Еда": 200})
        self.assertEqual(sum(stats["daily"].values()), 600)
        self.assertEqual(weekly_summary(101)["spent"], 600)
        self.assertEqual(radar_after["weekly"]["current"], 600)
        report = get_report_data(101, stats["start"], stats["end"])
        self.assertEqual(report["expense_total"], 600)
        transfer(101, wallet, "main", 700, "back")
        repository.delete_extra_account(101, account_id)
        self.assertEqual(analytics_payload(101)["expenses"], 600)

    def test_statistics_are_per_user_period_and_include_negative_refunds(self):
        repository.add_income(101, 10000, 0)
        start = repository.financial_period_start(101)
        with db.get_connection() as conn:
            for user, day, kind, amount in [
                (101, start, "wallet_expense", 500),
                (101, start, "wallet_expense", -100),
                (101, start - timedelta(days=1), "wallet_expense", 200),
                (202, start, "wallet_expense", 900),
                (101, start, "wallet_transfer", 2000),
            ]:
                conn.execute("INSERT INTO transactions(user_id,created_at,kind,amount,description) VALUES (?,?,?,?,?)",
                             (user, day.isoformat(), kind, amount, "Еда"))
        payload = analytics_payload(101)
        self.assertEqual(payload["expenses"], 400)
        self.assertEqual(payload["categories"], [{"name": "Еда", "amount": 400, "count": 2}])
        self.assertEqual(comparison(101), (400, 200))
        self.assertEqual(repository.get_status_snapshot(101)["remaining"], 10000)

    def test_api_charts_include_wallet_spending_but_keep_users_isolated(self):
        repository.add_income(101, 10000, 0)
        repository.add_to_savings(101, 1000)
        spend(101, "savings", 300, "Такси", "taxi")
        response = self.client.get("/api/dashboard")
        self.assertEqual(response.status_code, 200)
        dashboard = response.json()
        self.assertEqual(dashboard["analytics"]["expenses"], 300)
        self.assertEqual(dashboard["analytics"]["categories"][0]["amount"], 300)
        self.assertEqual(dashboard["state"]["available"], 9000)
        self.assertEqual(dashboard["radar"]["calculation"]["period_spending"], 0)
        self.assertEqual(analytics_payload(202)["expenses"], 0)
