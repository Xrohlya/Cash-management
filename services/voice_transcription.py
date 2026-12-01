"""Bounded local audio recognition. No audio or transcript is logged."""
import asyncio
import os
import shutil
from pathlib import Path

MAX_DURATION = 60
MAX_BYTES = 5 * 1024 * 1024
MODEL = Path(__file__).resolve().parents[1] / "data/voice-models/ggml-small.bin"


class VoiceError(ValueError):
    pass


async def run_process(*args, timeout=90):
    process = await asyncio.create_subprocess_exec(
        *map(str, args), stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        await asyncio.wait_for(process.wait(), timeout)
    except (TimeoutError, asyncio.CancelledError):
        if process.returncode is None:
            process.kill()
        await process.wait()
        raise
    if process.returncode:
        raise VoiceError("Не удалось распознать запись. Попробуй ещё раз или напиши текстом.")


def local_tools():
    whisper = shutil.which(os.getenv("WHISPER_CLI", "whisper-cli"))
    ffmpeg = shutil.which("ffmpeg")
    model = Path(os.getenv("WHISPER_MODEL", str(MODEL)))
    if not whisper or not ffmpeg or not model.is_file():
        raise VoiceError("Голосовой ввод ещё не настроен на компьютере бота. Пока напиши текстом.")
    return whisper, ffmpeg, model


async def transcribe(audio: Path):
    whisper, ffmpeg, model = local_tools()
    wav = audio.with_suffix(".wav")
    output = audio.parent / "recognized"
    await run_process(ffmpeg, "-nostdin", "-v", "error", "-y", "-i", audio,
                      "-t", MAX_DURATION, "-ar", "16000", "-ac", "1",
                      "-c:a", "pcm_s16le", wav, timeout=20)
    await run_process(whisper, "-m", model, "-f", wav, "-l", "ru", "-t", "4",
                      "-nt", "-otxt", "-of", output, timeout=120)
    text = output.with_suffix(".txt").read_text(encoding="utf-8").strip()
    if not text or len(text) > 1000:
        raise VoiceError("Не разобрал речь. Запиши одну короткую операцию или напиши текстом.")
    return text
