import os
import io
from groq import Groq
from loguru import logger

client = Groq(api_key=os.getenv("GROQ_API_KEY"))


def transcribe_audio(audio_bytes: bytes, filename: str = "audio.webm") -> str:
    """
    Transcribe audio bytes to text using Groq's Whisper API.
    Returns the transcribed text, or raises on failure.
    """
    try:
        transcription = client.audio.transcriptions.create(
            file=(filename, audio_bytes),
            model="whisper-large-v3-turbo",
            response_format="text",
            language="en",
            temperature=0.0,
        )
        text = transcription if isinstance(transcription, str) else getattr(transcription, "text", str(transcription))
        logger.info(f"Transcribed audio -> {text!r}")
        return text.strip()
    except Exception as e:
        logger.error(f"Transcription failed: {e}")
        raise


def synthesize_speech(text: str, voice: str = "austin") -> bytes:
    """
    Convert text to speech using Groq's Orpheus TTS API.
    Returns WAV audio bytes.
    """
    try:
        safe_text = text if len(text) <= 1000 else text[:1000] + "..."

        response = client.audio.speech.create(
            model="canopylabs/orpheus-v1-english",
            voice=voice,
            input=safe_text,
            response_format="wav",
        )
        audio_bytes = response.read() if hasattr(response, "read") else response.content
        logger.info(f"Synthesized speech for {len(text)} chars of text")
        return audio_bytes
    except Exception as e:
        logger.error(f"Speech synthesis failed: {e}")
        raise