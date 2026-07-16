from __future__ import annotations

import hashlib
import io
import json
import re
from pathlib import Path

from docx import Document


VOICES = [
    "alloy",
    "ash",
    "ballad",
    "coral",
    "echo",
    "fable",
    "onyx",
    "nova",
    "sage",
    "shimmer",
    "verse",
    "marin",
    "cedar",
]

TONE_PROMPTS = {
    "Clear and conversational": (
        "Sound like an experienced course facilitator speaking directly to one learner. "
        "Use relaxed, conversational phrasing, varied sentence rhythm, and light emphasis on key ideas. "
        "Avoid an announcer voice, repetitive melody, and upward inflection at the end of statements."
    ),
    "Warm and encouraging": (
        "Sound warm, attentive, and genuinely interested in the learner's success. Use subtle emotional "
        "variation, gentle emphasis, and an inviting cadence without becoming promotional or overly cheerful."
    ),
    "Professional and polished": (
        "Deliver this with confident clarity and a composed, human presence. Keep the rhythm fluid and "
        "engaging, with purposeful emphasis rather than a formal broadcast or corporate-announcer style."
    ),
    "Calm and reassuring": (
        "Use a grounded, unhurried delivery that feels supportive and trustworthy. Let important ideas breathe, "
        "soften transitions, and avoid sounding sleepy, detached, or overly solemn."
    ),
    "Energetic and upbeat": (
        "Bring authentic energy and forward momentum while remaining natural. Vary the intensity, emphasize "
        "action words, and avoid sustained high enthusiasm or a sales-pitch cadence."
    ),
    "Authoritative and confident": (
        "Speak with assured expertise and clear intent. Use measured emphasis and decisive sentence endings, "
        "while staying approachable rather than stern, theatrical, or domineering."
    ),
    "Reflective and thoughtful": (
        "Use a thoughtful, present delivery with gentle changes in pace and emphasis. Allow ideas to land "
        "naturally without becoming hesitant, melancholy, or monotonous."
    ),
}

TONES = list(TONE_PROMPTS)


def split_paragraphs(text: str) -> list[str]:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return []
    return [
        re.sub(r"[ \t]*\n[ \t]*", " ", paragraph).strip()
        for paragraph in re.split(r"\n\s*\n+", normalized)
        if paragraph.strip()
    ]


def parse_uploaded_script(filename: str, content: bytes) -> list[str]:
    suffix = Path(filename).suffix.lower()
    if suffix == ".docx":
        try:
            document = Document(io.BytesIO(content))
        except Exception as exc:
            raise ValueError("The DOCX file could not be read. Confirm it is a valid Word document.") from exc
        return [paragraph.text.strip() for paragraph in document.paragraphs if paragraph.text.strip()]

    if suffix == ".txt":
        decoded = None
        for encoding in ("utf-8-sig", "utf-8", "cp1252"):
            try:
                decoded = content.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if decoded is None:
            raise ValueError("The TXT file encoding is not supported. Save it as UTF-8 and try again.")
        return split_paragraphs(decoded)

    raise ValueError("Only DOCX and TXT files are supported.")


def chunk_text(text: str, limit: int = 4000) -> list[str]:
    """Split long API input without changing the user's visible paragraph blocks."""
    text = text.strip()
    if not text:
        return []
    if len(text) <= limit:
        return [text]

    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        if len(sentence) > limit:
            if current:
                chunks.append(current)
                current = ""
            words = sentence.split()
            word_chunk = ""
            for word in words:
                if len(word) > limit:
                    if word_chunk:
                        chunks.append(word_chunk)
                        word_chunk = ""
                    chunks.extend(word[start : start + limit] for start in range(0, len(word), limit))
                    continue
                candidate = f"{word_chunk} {word}".strip()
                if len(candidate) > limit and word_chunk:
                    chunks.append(word_chunk)
                    word_chunk = word
                else:
                    word_chunk = candidate
            if word_chunk:
                current = word_chunk
            continue

        candidate = f"{current} {sentence}".strip()
        if len(candidate) > limit and current:
            chunks.append(current)
            current = sentence
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks


def describe_pace(speed: float) -> str:
    if speed <= 0.8:
        return "Use a deliberately slow pace, while preserving natural phrasing and emotional variation."
    if speed < 0.97:
        return "Use a slightly relaxed pace, with natural variation instead of stretching every word equally."
    if speed <= 1.03:
        return "Use a natural conversational pace, varying slightly as meaning and emphasis require."
    if speed < 1.2:
        return "Use a slightly brisk pace, while keeping clear articulation and natural breathing room."
    return "Use a quick, energetic pace without rushing important phrases or flattening the delivery."


def describe_block_position(position: int | None, total_blocks: int | None) -> str | None:
    if not position or not total_blocks:
        return None
    if total_blocks == 1:
        return "This is the complete narration, so give it a clear opening, a natural arc, and a resolved ending."
    if position == 1:
        return "This is the opening block. Welcome the learner in and establish an engaging, confident tone."
    if position == total_blocks:
        return "This is the final block. Give it a sense of completion and finish with a settled cadence."
    return (
        f"This is block {position} of {total_blocks}. Continue as part of one connected lesson, "
        "using a smooth transition rather than sounding like a fresh recording."
    )


def build_voice_instructions(
    tone: str,
    pronunciations: list[dict[str, str]],
    *,
    speed: float = 1.0,
    project_direction: str = "",
    performance_direction: str = "",
    position: int | None = None,
    total_blocks: int | None = None,
) -> str:
    instructions = [
        TONE_PROMPTS.get(tone, f"Use a {tone.lower()} delivery with natural, expressive variation."),
        describe_pace(speed),
        "Read only the supplied narration. Do not add, omit, paraphrase, or announce these instructions.",
        "Use natural breaths, meaningful emphasis, varied cadence, and decisive sentence endings. "
        "Do not read punctuation aloud.",
    ]
    if project_direction.strip():
        instructions.append(f"Project context: {project_direction.strip()}")
    position_direction = describe_block_position(position, total_blocks)
    if position_direction:
        instructions.append(position_direction)
    if performance_direction.strip():
        instructions.append(f"Direction for this block: {performance_direction.strip()}")
    clean_entries = [
        (item.get("term", "").strip(), item.get("pronunciation", "").strip())
        for item in pronunciations
        if item.get("term", "").strip() and item.get("pronunciation", "").strip()
    ]
    if clean_entries:
        pronunciation_text = "; ".join(
            f'{term}: pronounce as "{pronunciation}"' for term, pronunciation in clean_entries
        )
        instructions.append(f"Use these project-wide pronunciations: {pronunciation_text}.")
    return " ".join(instructions)


def block_fingerprint(
    block: dict,
    voice: str,
    pronunciations: list[dict[str, str]],
    *,
    project_direction: str = "",
    generation_context: str = "",
    position: int | None = None,
    total_blocks: int | None = None,
) -> str:
    payload = {
        "text": block.get("text", "").strip(),
        "tone": block.get("tone"),
        "pace": round(float(block.get("pace", 1.0)), 2),
        "performance_direction": block.get("performance_direction", "").strip(),
        "voice": voice,
        "pronunciations": pronunciations,
        "project_direction": project_direction.strip(),
        "generation_context": generation_context.strip(),
        "position": position,
        "total_blocks": total_blocks,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def final_fingerprint(blocks: list[dict]) -> str:
    payload = [
        {
            "id": block["id"],
            "audio": block.get("generated_fingerprint"),
            "pause": round(float(block.get("pause", 0)), 2),
        }
        for block in blocks
    ]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
