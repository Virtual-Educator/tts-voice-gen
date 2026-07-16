from __future__ import annotations

import re

import requests

from voiceover.audio import AudioAssemblyError, assemble_voiceover
from voiceover.core import chunk_text


API_BASE = "https://api.elevenlabs.io"
OUTPUT_FORMAT = "mp3_44100_128"

MODELS = {
    "eleven_multilingual_v2": "Multilingual v2 — stable, high-quality course narration",
    "eleven_v3": "Eleven v3 — most expressive (more variable)",
    "eleven_flash_v2_5": "Flash v2.5 — faster and lower cost",
}

TONE_STABILITY = {
    "Clear and conversational": 0.5,
    "Warm and encouraging": 0.45,
    "Professional and polished": 0.65,
    "Calm and reassuring": 0.7,
    "Energetic and upbeat": 0.35,
    "Authoritative and confident": 0.55,
    "Reflective and thoughtful": 0.6,
}

V3_TONE_TAGS = {
    "Clear and conversational": "[conversational]",
    "Warm and encouraging": "[warmly]",
    "Professional and polished": "[confidently]",
    "Calm and reassuring": "[calmly]",
    "Energetic and upbeat": "[excited]",
    "Authoritative and confident": "[authoritatively]",
    "Reflective and thoughtful": "[thoughtfully]",
}


class ElevenLabsError(RuntimeError):
    pass


def _error_detail(response: requests.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text.strip() or f"HTTP {response.status_code}"

    detail = payload.get("detail", payload)
    if isinstance(detail, dict):
        return str(detail.get("message") or detail.get("status") or detail)
    return str(detail)


def list_voices(api_key: str) -> list[dict]:
    voices: list[dict] = []
    next_page_token: str | None = None

    try:
        while True:
            params: dict[str, str | int | bool] = {
                "page_size": 100,
                "sort": "name",
                "sort_direction": "asc",
                "include_total_count": False,
            }
            if next_page_token:
                params["next_page_token"] = next_page_token
            response = requests.get(
                f"{API_BASE}/v2/voices",
                headers={"xi-api-key": api_key},
                params=params,
                timeout=30,
            )
            if not response.ok:
                raise ElevenLabsError(
                    f"ElevenLabs could not load voices: {_error_detail(response)}"
                )
            payload = response.json()
            voices.extend(payload.get("voices", []))
            if not payload.get("has_more"):
                break
            next_page_token = payload.get("next_page_token")
            if not next_page_token:
                break
    except ElevenLabsError:
        raise
    except requests.RequestException as exc:
        raise ElevenLabsError(f"ElevenLabs could not load voices: {exc}") from exc
    except (TypeError, ValueError) as exc:
        raise ElevenLabsError("ElevenLabs returned an invalid voice-list response.") from exc

    return sorted(
        [voice for voice in voices if voice.get("voice_id") and voice.get("name")],
        key=lambda voice: voice["name"].casefold(),
    )


def apply_pronunciations(text: str, pronunciations: list[dict[str, str]]) -> str:
    result = text
    for item in pronunciations:
        term = item.get("term", "").strip()
        pronunciation = item.get("pronunciation", "").strip()
        if not term or not pronunciation:
            continue
        result = re.sub(
            rf"(?<!\w){re.escape(term)}(?!\w)",
            lambda _match, replacement=pronunciation: replacement,
            result,
            flags=re.IGNORECASE,
        )
    return result


def _v3_directed_text(text: str, tone: str, performance_direction: str) -> str:
    tags = [V3_TONE_TAGS.get(tone, "")]
    if performance_direction.strip():
        clean_direction = performance_direction.strip().strip("[]")[:300]
        tags.append(f"[{clean_direction}]")
    prefix = " ".join(tag for tag in tags if tag)
    return f"{prefix} {text}".strip()


def generate_speech(
    *,
    api_key: str,
    text: str,
    voice_id: str,
    model_id: str,
    tone: str,
    speed: float,
    pronunciations: list[dict[str, str]],
    performance_direction: str = "",
    previous_text: str = "",
    next_text: str = "",
) -> bytes:
    if not voice_id:
        raise ElevenLabsError("Choose an ElevenLabs voice before generating audio.")

    spoken_text = apply_pronunciations(text, pronunciations)
    chunks = chunk_text(spoken_text)
    if not chunks:
        raise ElevenLabsError("Enter spoken text before generating audio.")

    generated: list[bytes] = []
    try:
        for index, chunk in enumerate(chunks):
            request_text = (
                _v3_directed_text(chunk, tone, performance_direction)
                if model_id == "eleven_v3"
                else chunk
            )
            prior_context = chunks[index - 1] if index > 0 else previous_text
            following_context = chunks[index + 1] if index + 1 < len(chunks) else next_text
            voice_settings = {
                "stability": TONE_STABILITY.get(tone, 0.5),
                "similarity_boost": 0.75,
                "style": 0.0,
                "speed": min(1.2, max(0.7, float(speed))),
            }
            if model_id != "eleven_v3":
                voice_settings["use_speaker_boost"] = True

            payload: dict = {
                "text": request_text,
                "model_id": model_id,
                "voice_settings": voice_settings,
            }
            if prior_context.strip():
                payload["previous_text"] = apply_pronunciations(
                    prior_context, pronunciations
                )
            if following_context.strip():
                payload["next_text"] = apply_pronunciations(
                    following_context, pronunciations
                )

            response = requests.post(
                f"{API_BASE}/v1/text-to-speech/{voice_id}",
                headers={"xi-api-key": api_key, "Content-Type": "application/json"},
                params={"output_format": OUTPUT_FORMAT},
                json=payload,
                timeout=180,
            )
            if not response.ok:
                raise ElevenLabsError(
                    f"ElevenLabs could not generate this block: {_error_detail(response)}"
                )
            if not response.content:
                raise ElevenLabsError("ElevenLabs returned an empty audio response.")
            generated.append(response.content)
    except ElevenLabsError:
        raise
    except requests.RequestException as exc:
        raise ElevenLabsError(f"ElevenLabs audio generation failed: {exc}") from exc

    if len(generated) == 1:
        return generated[0]
    try:
        return assemble_voiceover([(audio, 0.0) for audio in generated])
    except AudioAssemblyError as exc:
        raise ElevenLabsError(str(exc)) from exc
