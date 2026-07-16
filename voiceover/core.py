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

TONES = [
    "Clear and conversational",
    "Warm and encouraging",
    "Professional and polished",
    "Calm and reassuring",
    "Energetic and upbeat",
    "Authoritative and confident",
    "Reflective and thoughtful",
]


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


def build_voice_instructions(tone: str, pronunciations: list[dict[str, str]]) -> str:
    instructions = [
        f"Speak in a {tone.lower()} delivery.",
        "Read the supplied narration naturally and do not add, omit, or paraphrase words.",
    ]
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


def block_fingerprint(block: dict, voice: str, pronunciations: list[dict[str, str]]) -> str:
    payload = {
        "text": block.get("text", "").strip(),
        "tone": block.get("tone"),
        "pace": round(float(block.get("pace", 1.0)), 2),
        "voice": voice,
        "pronunciations": pronunciations,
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
