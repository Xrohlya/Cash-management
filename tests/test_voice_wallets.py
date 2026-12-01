import unittest
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace

from tests import test_voice
from bot.routes import voice
from bot.routes.common import clear_pending, pending
from database import repository
from database.db import get_connection
from database.wallets import transfer
from services.voice_operation import parse_voice_operation
from services.analytics import current_period_stats


class VoiceWalletParserTest(unittest.TestCase):
    def test_savings_before_or_after_expense(self):
        for text in ("С накопительного счёта потратил 150 рублей на еду",
                     "Потратил сто пятьдесят рублей на еду из накоплений",
                     "Потратил 150 с накопительного счета на еду",
                     "Из накоплений потратила 150 рублей на еду"):
            with self.subTest(text=text):
                result = parse_voice_operation(text)
                self.assertEqual((result["wallet"], result["amount"], result["description"]),
                                 ("savings", 150, "Еда"))

    def test_named_account_and_default(self):
        accounts = [{"id": 7, "name": "Отпуск 2027"}]
        for text in ("Со счета Отпуск 2027 потратил 150 на еду",
                     "Потратил 150 рублей со счета «Отпуск 2027» на еду"):
            result = parse_voice_operation(text, accounts)
            self.assertEqual(result["wallet"], "account:7")
            self.assertEqual(result["amount"], 150)
            self.assertEqual(result["description"], "Еда")
        self.assertEqual(parse_voice_operation("потратил 150 на еду")["wallet"], "main")
        self.assertEqual(parse_voice_operation("с основного счета потратил 150 на еду")["wallet"], "main")
        with self.assertRaises(ValueError):
            parse_voice_operation("со счета Отпуск 2028 потратил 150 на еду", accounts)
        with self.assertRaises(ValueError):
            parse_voice_operation("потратил 150 с карты Неизвестная на еду", accounts)

    def test_unknown_ambiguous_and_income_wallet_rejected(self):
        for text in ("со счета Чужой потратил 150 на еду",
                     "с накопительного счета потратил 150 из накоплений на еду",
                     "из накоплений получил 150 рублей",
                     "потратил 150 со счета Отпуск и со счета Резерв"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_voice_operation(text)


class VoiceWalletDatabaseTest(unittest.TestCase):
    setUp = test_voice.VoiceDatabaseTest.setUp
    tearDown = test_voice.VoiceDatabaseTest.tearDown

    def test_savings_spend_preserves_main_and_includes_statistics(self):
        repository.add_income(101, 1000, 0)
        repository.add_to_savings(101, 500)
        operation = voice.prepare_operation(101, "с накопительного счета потратил 150 рублей на еду")
        self.assertEqual(repository.get_status_snapshot(101)["savings"], 500)
        voice.save_operation(101, operation, "savings")
        voice.save_operation(101, operation, "savings")
        snapshot = repository.get_status_snapshot(101)
        self.assertEqual(snapshot["savings"], 350)
        self.assertEqual(snapshot["remaining"], 500)
        self.assertEqual(current_period_stats(101)["expenses"], 150)
        with self.assertRaises(ValueError):
            voice.save_operation(101, operation | {"amount": 400}, "insufficient")
        self.assertEqual(repository.get_status_snapshot(101)["remaining"], 500)

    def test_extra_account_ownership_and_deleted_account(self):
        repository.add_income(101, 1000, 0)
        repository.create_extra_account(101, "Отпуск")
        account = repository.list_extra_accounts(101)[0]
        wallet = f"account:{account['id']}"
        transfer(101, "main", wallet, 300, "fund")
        operation = voice.prepare_operation(101, "со счета Отпуск потратил 150 на еду")
        with self.assertRaises(ValueError):
            voice.prepare_operation(202, "со счета Отпуск потратил 150 на еду")
        voice.save_operation(101, operation, "extra")
        voice.save_operation(101, operation, "extra")
        self.assertEqual(repository.list_extra_accounts(101)[0]["balance"], 150)
        self.assertEqual(repository.get_status_snapshot(101)["remaining"], 700)
        with self.assertRaises(ValueError):
            voice.save_operation(202, operation, "foreign")
        with get_connection() as conn:
            conn.execute("UPDATE extra_accounts SET name='Другое' WHERE id=?", (account["id"],))
        with self.assertRaises(ValueError):
            voice.save_operation(101, operation, "renamed")
        with get_connection() as conn:
            conn.execute("UPDATE extra_accounts SET active=0 WHERE id=?", (account["id"],))
        with self.assertRaises(ValueError):
            voice.save_operation(101, operation, "deleted")


class VoiceWalletPreviewTest(unittest.IsolatedAsyncioTestCase):
    async def test_confirmation_explicitly_names_savings_without_posting(self):
        async def download(_voice, destination, **kwargs):
            destination.write_bytes(b"audio")
        message = SimpleNamespace(from_user=SimpleNamespace(id=101),
                                  voice=SimpleNamespace(duration=4, file_size=5),
                                  bot=SimpleNamespace(download=download))
        operation = parse_voice_operation("с накопительного счета потратил 150 на еду") | {"source": None}
        try:
            with patch.object(voice, "local_tools"), patch.object(voice, "transcribe", AsyncMock(return_value="с накопительного счета потратил 150 на еду")), patch.object(voice, "prepare_operation", return_value=operation), patch.object(voice, "save_operation") as save, patch.object(voice, "send_transient", AsyncMock()) as send, patch.object(voice, "delete_user_message", AsyncMock()):
                await voice.receive_voice(message)
                save.assert_not_called()
                self.assertIn("Вы точно уверены?", send.call_args.args[1])
                self.assertIn("Накопления", send.call_args.args[1])
                self.assertEqual(pending[101]["operation"]["wallet"], "savings")
        finally:
            clear_pending(101)
