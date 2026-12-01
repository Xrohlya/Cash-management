import asyncio
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from bot.routes import voice
from bot.routes.common import pending, clear_pending, set_pending
from database import db, repository
from services.voice_operation import parse_voice_operation
from services.voice_transcription import run_process


class VoiceParserTest(unittest.TestCase):
    def test_numeric_and_spoken_amounts(self):
        for text, amount in (("Потратил 450 рублей на продукты.", 450),
                             ("Потратила четыреста пятьдесят рублей на продукты", 450),
                             ("Получил тридцать тысяч пятьсот рублей кафе", 30500),
                             ("получил 200 000 рублей", 200000),
                             ("получил 30 тысяч рублей", 30000),
                             ("получил 1 миллион 200 тысяч рублей", 1200000),
                             ("потратил 450,50 рублей на такси", 450.5)):
            with self.subTest(text=text):
                self.assertEqual(parse_voice_operation(text)["amount"], amount)
        self.assertEqual(parse_voice_operation("Потратил 450 на продукты")["description"], "Еда")
        self.assertEqual(parse_voice_operation("получил 200000")["source_hint"], "")

    def test_ambiguous_or_unsupported_commands_rejected(self):
        for text in ("потратил 100 на кофе и 200 на такси", "возврат 450 продукты",
                     "переведи 500 на основной", "потратил 200 со счета неизвестный",
                     "потратил 20 вчера", "получил -500", "потратил ноль на кофе",
                     "потратил двадцать тридцать рублей", "получил 30 тысяч тысяч",
                     "потратил 45 рублей 50 копеек", "тишина", "потратил 20 30"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_voice_operation(text)


class VoiceDatabaseTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.old = db.SQLITE_PATH, db.DATABASE_URL
        db.SQLITE_PATH, db.DATABASE_URL = Path(self.folder.name) / "test.db", ""
        db.init_db()

    def tearDown(self):
        db.SQLITE_PATH, db.DATABASE_URL = self.old
        self.folder.cleanup()

    def test_preview_no_posting_double_save_and_isolation(self):
        repository.add_income(101, 1000, 0)
        repository.add_income(202, 500, 0)
        op = voice.prepare_operation(101, "потратил 450 рублей на продукты")
        self.assertEqual(len(repository.recent_transactions(101)), 1)
        voice.save_operation(101, op, "token")
        voice.save_operation(101, op, "token")
        self.assertEqual(repository.get_status_snapshot(101)["remaining"], 550)
        self.assertEqual(repository.get_status_snapshot(202)["remaining"], 500)
        with self.assertRaises(ValueError):
            voice.save_operation(101, op | {"amount": 600}, "second")
        self.assertEqual(len(repository.recent_transactions(101)), 2)

    def test_income_source_confirmation_rechecks_percentage(self):
        repository.create_income_source(101, "Кафе", 6)
        op = voice.prepare_operation(101, "получил 1000 рублей кафе")
        self.assertEqual(repository.get_status_snapshot(101)["remaining"], 0)
        with self.assertRaises(ValueError):
            voice.prepare_operation(202, "получил 1000 рублей кафе")
        source_id = op["source"][0]
        repository.update_income_source(101, source_id, "Кафе", 10)
        with self.assertRaises(ValueError):
            voice.save_operation(101, op, "old")
        fresh = voice.prepare_operation(101, "получил 1000 рублей кафе")
        voice.save_operation(101, fresh, "fresh")
        voice.save_operation(101, fresh, "fresh")
        self.assertEqual(repository.get_status_snapshot(101)["remaining"], 900)


class VoiceWorkflowTest(unittest.IsolatedAsyncioTestCase):
    def tearDown(self):
        clear_pending(101)
        clear_pending(202)
        voice._processing = False

    async def test_confirmation_expiry_foreign_user_and_double_click(self):
        set_pending(101, "voice_operation", token="abc", expires=time.monotonic() + 300,
                    operation={"kind": "expense"})
        callback = SimpleNamespace(from_user=SimpleNamespace(id=202), data="voice_save:abc")
        with patch.object(voice, "save_operation") as save, patch.object(voice, "update_status", AsyncMock()), patch.object(voice, "edit_interface", AsyncMock()) as edit:
            await voice.confirm_voice(callback)
            save.assert_not_called()
            callback.from_user.id = 101
            pending[101]["expires"] = 0
            await voice.confirm_voice(callback)
            save.assert_not_called()
            edit.assert_awaited_once()
            set_pending(101, "voice_operation", token="abc", expires=time.monotonic() + 300, operation={})
            await asyncio.gather(voice.confirm_voice(callback), voice.confirm_voice(callback))
            save.assert_called_once_with(101, {}, "abc")

    async def test_voice_does_not_save_and_deletes_temporary_audio(self):
        seen = []
        async def download(_voice, destination, **kwargs):
            destination.write_bytes(b"audio")
            seen.append(destination)
        message = SimpleNamespace(from_user=SimpleNamespace(id=101),
                                  voice=SimpleNamespace(duration=4, file_size=5),
                                  bot=SimpleNamespace(download=download))
        with patch.object(voice, "local_tools"), patch.object(voice, "transcribe", AsyncMock(return_value="потратил 450 на продукты")), patch.object(voice, "prepare_operation", return_value={"kind": "expense", "amount": 450, "description": "Еда", "source": None}), patch.object(voice, "save_operation") as save, patch.object(voice, "send_transient", AsyncMock()) as send, patch.object(voice, "delete_user_message", AsyncMock()):
            await voice.receive_voice(message)
            save.assert_not_called()
            self.assertEqual(pending[101]["kind"], "voice_operation")
            self.assertIn("Сохранить", send.call_args.kwargs["reply_markup"].inline_keyboard[0][0].text)
            self.assertFalse(seen[0].exists())

    async def test_cancel_during_recognition_discards_result(self):
        async def transcribe(_path):
            clear_pending(101)
            return "потратил 450 на продукты"
        async def download(_voice, destination, **kwargs):
            destination.write_bytes(b"audio")
        message = SimpleNamespace(from_user=SimpleNamespace(id=101), voice=SimpleNamespace(duration=4, file_size=5), bot=SimpleNamespace(download=download))
        with patch.object(voice, "local_tools"), patch.object(voice, "transcribe", transcribe), patch.object(voice, "prepare_operation", return_value={}), patch.object(voice, "send_transient", AsyncMock()) as send:
            await voice.receive_voice(message)
            self.assertNotIn(101, pending)
            self.assertEqual(send.await_count, 1)

    async def test_timeout_kills_subprocess(self):
        process = SimpleNamespace(returncode=None, wait=AsyncMock(side_effect=[TimeoutError, None]), kill=lambda: None)
        with patch("asyncio.create_subprocess_exec", AsyncMock(return_value=process)), patch.object(process, "kill") as kill:
            with self.assertRaises(TimeoutError):
                await run_process("fake", timeout=0.1)
            kill.assert_called_once()
