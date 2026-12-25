import tempfile,unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from database import db,repository
from database.wallets import spend
from database.payment_overview import payment_overview
from services.budget import status

class PaymentViewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.old=db.SQLITE_PATH,db.DATABASE_URL
        db.SQLITE_PATH,db.DATABASE_URL=Path(self.temp.name)/"payment.sqlite",""
        db.init_db()
    def tearDown(self):
        db.SQLITE_PATH,db.DATABASE_URL=self.old
        self.temp.cleanup()
    def test_paid_housing_from_savings_and_future_rule(self):
        u=100
        repository.add_income(u,50000,0)
        repository.add_to_savings(u,20000)
        spend(u,"savings",12000,"Квартира","rent-test-123")
        repository.add_recurring_payment(u,"Интернет",700,"expense",15)
        today=date.today()
        with db.get_connection() as c:
            c.execute("UPDATE recurring_payments SET last_run=? WHERE user_id=?",(today.isoformat(),u))
        start=repository.financial_period_start(u);end=repository.financial_period_end(u)
        data=payment_overview(u,start,end,today)
        self.assertEqual(data["housing_total"],12000)
        self.assertEqual(data["housing"][0]["wallet"],"Накопления")
        expected=date(today.year+(today.month==12),1 if today.month==12 else today.month+1,15)
        self.assertEqual(data["upcoming"][0]["due"],expected.isoformat())
        self.assertIsNone(data["upcoming"][0]["last"])
        self.assertEqual(data["paid_total"],12000)
        self.assertEqual(data["today_total"],12000)
        self.assertEqual(repository.get_status_snapshot(u)["remaining"],30000)
        text=status(u)
        self.assertIn("Квартира: <b>12 000 ₽",text)
        self.assertIn("Интернет: <b>700 ₽",text)
        self.assertIn("<blockquote expandable>",text)
        self.assertIn("Накопления",text)
        self.assertLess(len(text),4096)
    def test_no_invented_housing_paid(self):
        u=101
        repository.add_income(u,1000,0)
        stats=payment_overview(u,repository.financial_period_start(u),repository.financial_period_end(u))
        self.assertEqual(stats["housing"],[])
        self.assertFalse(stats["upcoming"])
