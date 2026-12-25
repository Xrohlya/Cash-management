import tempfile,unittest
from pathlib import Path
from database import db, repository
from database.ledger_view import ledger_view,annotate_history
from database.wallets import spend, transfer
from datetime import date

class LedgerViewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old=db.SQLITE_PATH,db.DATABASE_URL
        db.SQLITE_PATH,db.DATABASE_URL=Path(self.tmp.name)/"ledger.sqlite",""
        db.init_db()
    def tearDown(self):
        db.SQLITE_PATH,db.DATABASE_URL=self.old
        self.tmp.cleanup()
    def test_salary_and_separate_wallets(self):
        uid=101
        repository.add_income(uid,123.45,0,"Перенос")
        repository.create_income_source(uid,"Работа",6)
        source=repository.list_income_sources(uid)[0]
        repository.add_income_from_source(uid,10000,source["id"],"Работа",request_id="salary-00001")
        repository.add_to_savings(uid,3000,request_id="savings-00001")
        spend(uid,"savings",400,"Квартира","rent-000001")
        repository.create_extra_account(uid,"Брат")
        account=repository.list_extra_accounts(uid)[0]
        transfer(uid,"main","account:"+str(account["id"]),1000,"transfer-00001")
        spend(uid,"main",250,"Продукты","expense-000001")
        view=ledger_view(uid)
        self.assertTrue(view["verified"])
        self.assertEqual(view["last_income"]["before"],123.45)
        self.assertEqual(view["last_income"]["net"],9400)
        self.assertEqual(view["last_income"]["after"],9523.45)
        self.assertEqual(view["available"],5273.45)
        self.assertEqual(view["saved"],3000)
        self.assertEqual(view["purchases"],250)
        self.assertEqual(view["transfers"],1000)
        self.assertEqual(view["savings"],2600)
        rows=annotate_history(uid,repository.recent_transactions(uid))
        self.assertEqual(rows[0]["main_balance_after"],5273.45)
        self.assertEqual(ledger_view(999)["balances"],{})
        # No fake historical balances if the persisted total fails reconstruction.
        with db.get_connection() as conn:
            conn.execute("UPDATE months SET budget=budget+1 WHERE user_id=?",(uid,))
        self.assertFalse(ledger_view(uid)["verified"])
        self.assertEqual(ledger_view(uid)["balances"],{})
