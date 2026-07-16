import io

from docx import Document

from voiceover.core import (
    block_fingerprint,
    build_voice_instructions,
    chunk_text,
    final_fingerprint,
    parse_uploaded_script,
    split_paragraphs,
)


def test_split_paragraphs_keeps_wrapped_lines_together():
    script = "First line\ncontinues here.\n\nSecond paragraph."
    assert split_paragraphs(script) == ["First line continues here.", "Second paragraph."]


def test_parse_docx_uses_nonempty_word_paragraphs():
    document = Document()
    document.add_paragraph("Opening")
    document.add_paragraph("")
    document.add_paragraph("Closing")
    buffer = io.BytesIO()
    document.save(buffer)
    assert parse_uploaded_script("script.docx", buffer.getvalue()) == ["Opening", "Closing"]


def test_parse_txt_handles_utf8_bom():
    assert parse_uploaded_script("script.txt", "One\n\nTwo".encode("utf-8-sig")) == ["One", "Two"]


def test_chunk_text_respects_limit_and_preserves_words():
    text = " ".join(["narration"] * 120)
    chunks = chunk_text(text, limit=80)
    assert len(chunks) > 1
    assert all(len(chunk) <= 80 for chunk in chunks)
    assert " ".join(chunks) == text


def test_chunk_text_hard_splits_a_single_oversized_token():
    chunks = chunk_text("x" * 81, limit=40)
    assert [len(chunk) for chunk in chunks] == [40, 40, 1]


def test_instructions_include_expressive_context_pace_and_pronunciations():
    result = build_voice_instructions(
        "Warm and encouraging",
        [{"term": "WCAG", "pronunciation": "W-C-A-G"}],
        speed=0.9,
        project_direction="Teach adult learners.",
        performance_direction="Show genuine excitement without sounding promotional.",
        position=2,
        total_blocks=4,
    )
    assert "genuinely interested" in result
    assert "slightly relaxed pace" in result
    assert "Project context: Teach adult learners." in result
    assert "block 2 of 4" in result
    assert "genuine excitement" in result
    assert 'WCAG: pronounce as "W-C-A-G"' in result


def test_fingerprints_change_for_generation_and_assembly_inputs():
    block = {"id": "a", "text": "Hello", "tone": "Calm", "pace": 1.0, "pause": 0.5}
    first = block_fingerprint(block, "coral", [])
    block["pace"] = 1.1
    second = block_fingerprint(block, "coral", [])
    assert first != second

    contextual = block_fingerprint(
        block,
        "coral",
        [],
        project_direction="Speak to new managers.",
        position=1,
        total_blocks=2,
    )
    assert contextual != second
    contextual_neighbor = block_fingerprint(
        block,
        "coral",
        [],
        project_direction="Speak to new managers.",
        generation_context="previous:Welcome\nnext:Summary",
        position=1,
        total_blocks=2,
    )
    assert contextual_neighbor != contextual
    block["performance_direction"] = "Emphasize the final sentence."
    assert (
        block_fingerprint(
            block,
            "coral",
            [],
            project_direction="Speak to new managers.",
            position=1,
            total_blocks=2,
        )
        != contextual
    )

    block["generated_fingerprint"] = second
    final_one = final_fingerprint([block])
    block["pause"] = 1.0
    assert final_one != final_fingerprint([block])
