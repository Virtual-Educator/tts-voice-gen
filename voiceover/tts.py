from __future__ import annotations

from openai import OpenAI
from openai import OpenAIError

from voiceover.audio import AudioAssemblyError, assemble_voiceover
from voiceover.core import build_voice_instructions, chunk_text


MODEL = "gpt-4o-mini-tts"


class SpeechGenerationError(RuntimeError):
    pass


def generate_speech(
    *,
    api_key: str,
    text: str,
    voice: str,
    tone: str,
    speed: float,
    pronunciations: list[dict[str, str]],
    project_direction: str = "",
    performance_direction: str = "",
    position: int | None = None,
    total_blocks: int | None = None,
) -> bytes:
    chunks = chunk_text(text)
    if not chunks:
        raise SpeechGenerationError("Enter spoken text before generating audio.")

    client = OpenAI(api_key=api_key)
    instructions = build_voice_instructions(
        tone,
        pronunciations,
        speed=speed,
        project_direction=project_direction,
        performance_direction=performance_direction,
        position=position,
        total_blocks=total_blocks,
    )
    generated: list[bytes] = []
    try:
        for chunk in chunks:
            with client.audio.speech.with_streaming_response.create(
                model=MODEL,
                voice=voice,
                input=chunk,
                instructions=instructions,
                response_format="mp3",
                speed=speed,
            ) as response:
                generated.append(response.read())
    except OpenAIError as exc:
        message = getattr(exc, "message", None) or str(exc)
        raise SpeechGenerationError(f"OpenAI could not generate this block: {message}") from exc
    except Exception as exc:
        raise SpeechGenerationError(f"Audio generation failed: {exc}") from exc

    if len(generated) == 1:
        return generated[0]
    try:
        return assemble_voiceover([(audio, 0.0) for audio in generated])
    except AudioAssemblyError as exc:
        raise SpeechGenerationError(str(exc)) from exc
