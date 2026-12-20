from __future__ import annotations

import asyncio
import importlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any
from urllib import request

from db_helper import load_env_file

GROQ_TRANSCRIPTIONS_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
DEFAULT_GROQ_WHISPER_MODEL = "whisper-large-v3-turbo"


def _strip_markdown_for_tts(text: str, max_chars: int = 900) -> str:
    """Clean markdown, tables, and emojis so TTS reads naturally."""
    cleaned = str(text or "")
    cleaned = re.sub(r"```[\s\S]*?```", " ", cleaned)
    cleaned = cleaned.replace("`", "")
    cleaned = re.sub(r"[#*_~]+", " ", cleaned)
    cleaned = re.sub(r"\|+", " ", cleaned)
    cleaned = re.sub(r"[^\x00-\x7F\u0600-\u06FF\s.,!?:-]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rsplit(" ", 1)[0].strip() + "."
    return cleaned


def _encode_multipart_audio(
    audio_bytes: bytes,
    filename: str = "voice_input.wav",
    model: str = DEFAULT_GROQ_WHISPER_MODEL,
    language_hint: str | None = None,
) -> tuple[bytes, str]:
    boundary = "----RoshniVoiceBoundary7MA4YWxkTrZu0gW"
    crlf = "\r\n"
    body = bytearray()

    def add_field(name: str, value: str) -> None:
        body.extend(f"--{boundary}{crlf}".encode("utf-8"))
        body.extend(f'Content-Disposition: form-data; name="{name}"{crlf}{crlf}'.encode("utf-8"))
        body.extend(f"{value}{crlf}".encode("utf-8"))

    add_field("model", model)
    add_field("response_format", "json")
    if language_hint:
        add_field("language", language_hint)

    safe_name = Path(filename).name or "voice_input.wav"
    body.extend(f"--{boundary}{crlf}".encode("utf-8"))
    body.extend(
        f'Content-Disposition: form-data; name="file"; filename="{safe_name}"{crlf}'.encode("utf-8")
        + f"Content-Type: application/octet-stream{crlf}{crlf}".encode("utf-8")
    )
    body.extend(audio_bytes)
    body.extend(f"{crlf}--{boundary}--{crlf}".encode("utf-8"))

    return bytes(body), f"multipart/form-data; boundary={boundary}"


def _transcribe_with_groq(
    audio_bytes: bytes,
    filename: str = "voice_input.wav",
    language_hint: str | None = None,
) -> tuple[str | None, str | None]:
    load_env_file()
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key or api_key == "your_groq_api_key_here":
        return None, "Groq API key not configured."

    payload_bytes, content_type = _encode_multipart_audio(
        audio_bytes=audio_bytes,
        filename=filename,
        model=DEFAULT_GROQ_WHISPER_MODEL,
        language_hint=language_hint,
    )
    req = request.Request(
        GROQ_TRANSCRIPTIONS_URL,
        data=payload_bytes,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": content_type,
            "User-Agent": "RoshniAssist/1.0",
        },
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            text = (data.get("text") or "").strip()
            if text:
                return text, None
            return None, "Empty transcript returned by Groq Whisper."
    except Exception as exc:
        return None, f"Groq Whisper unavailable ({type(exc).__name__})."


def _transcribe_with_faster_whisper(
    audio_bytes: bytes,
    filename: str = "voice_input.wav",
) -> tuple[str | None, str | None]:
    try:
        fw_mod: Any = importlib.import_module("faster_whisper")
        whisper_model_cls = getattr(fw_mod, "WhisperModel", None)
        if whisper_model_cls is None:
            return None, "WhisperModel not found in faster_whisper."
    except Exception:
        return None, "faster-whisper is not installed."

    suffix = Path(filename).suffix or ".wav"
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(audio_bytes)
            tmp_path = Path(tmp.name)

        model = whisper_model_cls("base", device="cpu", compute_type="int8")
        segments, _ = model.transcribe(str(tmp_path), beam_size=1)
        transcript = " ".join((getattr(seg, "text", "") or "").strip() for seg in segments).strip()
        if transcript:
            return transcript, None
        return None, "No speech detected in audio."
    except Exception as exc:
        return None, f"Local Whisper failed ({type(exc).__name__})."
    finally:
        if tmp_path and tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass


def transcribe_audio_bytes(
    audio_bytes: bytes | None,
    filename: str = "voice_input.wav",
    language: str = "Auto",
) -> dict[str, Any]:
    """Convert audio bytes to text using Groq Whisper first, falling back to faster-whisper."""
    if not audio_bytes:
        return {"ok": False, "text": "", "engine": None, "error": "No audio input received."}

    lang_code = None
    if (language or "").strip().lower() in {"urdu", "ur"}:
        lang_code = "ur"
    elif (language or "").strip().lower() in {"english", "en"}:
        lang_code = "en"

    text, groq_err = _transcribe_with_groq(audio_bytes, filename=filename, language_hint=lang_code)
    if text:
        return {"ok": True, "text": text, "engine": "groq_whisper", "error": None}

    local_text, local_err = _transcribe_with_faster_whisper(audio_bytes, filename=filename)
    if local_text:
        return {"ok": True, "text": local_text, "engine": "faster_whisper", "error": None}

    combined_err = " | ".join(p for p in [groq_err, local_err] if p) or "Speech-to-text failed."
    return {"ok": False, "text": "", "engine": None, "error": combined_err}


async def _run_edge_tts_async(edge_tts_mod: Any, text: str, voice: str, out_file: Path) -> None:
    communicator = edge_tts_mod.Communicate(text=text, voice=voice)
    await communicator.save(str(out_file))


def _synthesize_edge_tts_sync(edge_tts_mod: Any, text: str, voice: str) -> bytes | None:
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmp:
            tmp_path = Path(tmp.name)

        try:
            loop = asyncio.get_running_loop()
            if loop.is_running():
                import concurrent.futures

                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                    pool.submit(asyncio.run, _run_edge_tts_async(edge_tts_mod, text, voice, tmp_path)).result(timeout=25)
        except RuntimeError:
            asyncio.run(_run_edge_tts_async(edge_tts_mod, text, voice, tmp_path))

        if tmp_path.exists() and tmp_path.stat().st_size > 0:
            return tmp_path.read_bytes()
        return None
    except Exception:
        return None
    finally:
        if tmp_path and tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass


def _synthesize_windows_sapi_wav(text: str) -> bytes | None:
    """Offline Windows SAPI fallback (.wav) if edge-tts is unavailable."""
    if os.name != "nt":
        return None
    tmp_wav: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
            tmp_wav = Path(tmp.name)

        safe_txt = text.replace("'", " ")
        ps_cmd = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"$s.SetOutputToWaveFile('{str(tmp_wav)}'); "
            f"$s.Speak('{safe_txt}'); "
            "$s.Dispose()"
        )
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            timeout=20,
            check=False,
            capture_output=True,
        )
        if tmp_wav.exists() and tmp_wav.stat().st_size > 44:
            return tmp_wav.read_bytes()
        return None
    except Exception:
        return None
    finally:
        if tmp_wav and tmp_wav.exists():
            try:
                tmp_wav.unlink()
            except Exception:
                pass


def synthesize_speech_bytes(
    reply_text: str,
    language: str = "English",
) -> dict[str, Any]:
    """Generate MP3 (via edge-tts) or WAV (via Windows SAPI fallback) audio bytes."""
    spoken_text = _strip_markdown_for_tts(reply_text)
    if not spoken_text:
        return {"ok": False, "audio_bytes": b"", "mime_type": "audio/mpeg", "voice": None, "error": "Nothing to speak."}

    try:
        edge_tts_mod: Any = importlib.import_module("edge_tts")
    except Exception:
        wav_bytes = _synthesize_windows_sapi_wav(spoken_text)
        if wav_bytes:
            return {
                "ok": True,
                "audio_bytes": wav_bytes,
                "mime_type": "audio/wav",
                "voice": "Windows-SAPI-Fallback",
                "error": None,
            }
        return {
            "ok": False,
            "audio_bytes": b"",
            "mime_type": "audio/mpeg",
            "voice": None,
            "error": "edge-tts is not installed in this Python environment.",
        }

    lang_norm = (language or "English").strip().lower()
    if lang_norm in {"urdu", "ur"}:
        voices = ["ur-PK-AsadNeural", "ur-PK-UzmaNeural", "en-US-AriaNeural"]
    else:
        voices = ["en-US-GuyNeural", "en-US-AriaNeural"]

    for v in voices:
        mp3_bytes = _synthesize_edge_tts_sync(edge_tts_mod, spoken_text, v)
        if mp3_bytes:
            return {
                "ok": True,
                "audio_bytes": mp3_bytes,
                "mime_type": "audio/mpeg",
                "voice": v,
                "error": None,
            }

    wav_bytes = _synthesize_windows_sapi_wav(spoken_text)
    if wav_bytes:
        return {
            "ok": True,
            "audio_bytes": wav_bytes,
            "mime_type": "audio/wav",
            "voice": "Windows-SAPI-Fallback",
            "error": None,
        }

    return {
        "ok": False,
        "audio_bytes": b"",
        "mime_type": "audio/mpeg",
        "voice": None,
        "error": "Could not synthesize audio via edge-tts.",
    }