import tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch
from bot.routes import quick_operations as q
from bot.routes.common import pending
from database import db,repository

class QuickOperationsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.old=db.SQLITE_PATH,db.DATABASE_URL
        db.SQLITE_PATH,db.DATABASE_URL=Path(self.temp.name)/"test.sqlite",""
        db.init_db()
        self.user=SimpleNamespace(id=101)
        repository.add_income(101,10000,0)
        self.patches=[]
        for name in ("edit_interface","send_transient","update_status","delete_user_message","answer_callback"):
            p=patch.object(q,name,new_callable=AsyncMock);p.start();self.patches.append(p)
    async def asyncTearDown(self):
        for p in self.patches:p.stop()
        pending.clear()
        db.SQLITE_PATH,db.DATABASE_URL=self.old
        self.temp.cleanup()
    async def start(self,action):
        await q.start_quick(SimpleNamespace(from_user=self.user,data="quick:"+action))
        return pending[101]["token"]
    async def click(self,token,action):
        await q.quick_callback(SimpleNamespace(from_user=self.user,data=f"q:{token}:{action}"))
    async def type(self,text):
        await q.quick_amount(SimpleNamespace(from_user=self.user,text=text))
    async def test_expense_requires_confirmation_and_duplicate_callback_is_safe(self):
        token=await self.start("expense")
        await self.type("100 интернет")
        self.assertEqual(repository.get_status_snapshot(101)["remaining"],10000)
        await self.click(token,"confirm")
        await self.click(token,"confirm")
        self.assertEqual(repository.get_status_snapshot(101)["remaining"],9900)
        self.assertEqual(repository.recent_transactions(101)[0]["description"],"Интернет")
    async def test_source_income_confirmation_withholds_once(self):
        repository.create_income_source(101,"Работа",6)
        sid=repository.list_income_sources(101)[0]["id"]
        token=await self.start("income")
        await self.click(token,f"income:{sid}")
        await self.type("10 000")
        self.assertEqual(repository.get_status_snapshot(101)["remaining"],10000)
        await self.click(token,"confirm")
        await self.click(token,"confirm")
        self.assertEqual(repository.get_status_snapshot(101)["remaining"],19400)
    async def test_transfer_between_wallets(self):
        token=await self.start("transfer")
        await self.click(token,"from:main")
        await self.click(token,"to:savings")
        await self.type("600")
        await self.click(token,"confirm")
        self.assertEqual(repository.get_status_snapshot(101)["remaining"],9400)
        self.assertEqual(repository.get_savings(101),600)
    async def test_housing_preset_records_special_rent(self):
        token=await self.start("expense")
        await self.click(token,"category:rent")
        await self.type("500")
        await self.click(token,"confirm")
        self.assertEqual(repository.get_status_snapshot(101)["rent"],500)
    async def test_cancel_and_invalid_amount_never_record(self):
        token=await self.start("expense")
        await self.type("-50")
        self.assertEqual(pending[101]["step"],"amount")
        await self.click(token,"cancel")
        await self.click(token,"confirm")
        self.assertEqual(repository.get_status_snapshot(101)["remaining"],10000)
    async def test_real_router_intercepts_guided_text_before_generic_parser(self):
        from aiogram import Bot
        from aiogram.types import Message
        from bot.handlers import router
        await self.start("expense")
        bot=Bot("123456:test-token")
        msg=Message.model_validate({"message_id":50,"date":0,"chat":{"id":101,"type":"private"},"from":{"id":101,"is_bot":False,"first_name":"Demo"},"text":"200 магазин"}).as_(bot)
        try:
            await router.propagate_event("message",msg,bot=bot)
            self.assertEqual(pending[101]["step"],"confirm")
            self.assertEqual(repository.get_status_snapshot(101)["remaining"],10000)
        finally:await bot.session.close()

    async def test_uncertain_commit_repeated_confirmation_never_debits_twice(self):
        token=await self.start("expense")
        await self.type("100 магазин")
        normal=q.spend
        def committed_then_disconnected(*a,**kw):
            normal(*a,**kw)
            raise RuntimeError("lost reply")
        with patch.object(q,"spend",side_effect=committed_then_disconnected):
            await self.click(token,"confirm")
        self.assertTrue(pending[101]["uncertain"])
        await self.click(token,"confirm")
        self.assertEqual(repository.get_status_snapshot(101)["remaining"],9900)
    def test_strict_input(self):
        self.assertEqual(q.parse_input("1 250,50 магазин",True),(1250.5,"Магазин"))
        with self.assertRaises(ValueError):q.parse_input("100 20",False)
