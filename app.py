from __future__ import annotations

import os
import uuid

import pandas as pd
import streamlit as st

from voiceover.audio import AudioAssemblyError, assemble_voiceover
from voiceover.core import (
    TONES,
    VOICES,
    block_fingerprint,
    final_fingerprint,
    parse_uploaded_script,
    split_paragraphs,
)
from voiceover.tts import SpeechGenerationError, generate_speech


st.set_page_config(
    page_title="Editable Voiceover Generator",
    page_icon="🎙️",
    layout="wide",
)


def new_block(text: str = "") -> dict:
    return {
        "id": uuid.uuid4().hex,
        "text": text,
        "tone": "Clear and conversational",
        "pace": 1.0,
        "pause": 0.5,
        "audio": None,
        "generated_fingerprint": None,
        "approved": False,
    }


def initialize_state() -> None:
    defaults = {
        "blocks": [],
        "pronunciations": [],
        "voice": "marin",
        "final_audio": None,
        "final_audio_fingerprint": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def get_api_key() -> str | None:
    try:
        secret_key = st.secrets.get("OPENAI_API_KEY")
    except (FileNotFoundError, KeyError):
        secret_key = None
    return secret_key or os.getenv("OPENAI_API_KEY")


def reset_project(paragraphs: list[str]) -> None:
    # Remove old widget state because block IDs and their widgets are replaced.
    for key in list(st.session_state):
        if key.startswith(("text_", "tone_", "pace_", "pause_", "approve_")):
            del st.session_state[key]
    st.session_state.blocks = [new_block(paragraph) for paragraph in paragraphs]
    st.session_state.final_audio = None
    st.session_state.final_audio_fingerprint = None


def normalized_pronunciations(data: pd.DataFrame) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for row in data.fillna("").to_dict("records"):
        term = str(row.get("Term", "")).strip()
        pronunciation = str(row.get("Pronunciation", "")).strip()
        if term and pronunciation:
            rows.append({"term": term, "pronunciation": pronunciation})
    return rows


def render_script_import() -> None:
    st.subheader("1. Add your script")
    upload_tab, paste_tab = st.tabs(["Upload DOCX or TXT", "Paste script"])

    with upload_tab:
        uploaded = st.file_uploader("Choose a script", type=["docx", "txt"])
        if st.button("Create blocks from file", disabled=uploaded is None, use_container_width=True):
            try:
                paragraphs = parse_uploaded_script(uploaded.name, uploaded.getvalue())
                if not paragraphs:
                    st.warning("The file does not contain any non-empty paragraphs.")
                else:
                    reset_project(paragraphs)
                    st.success(f"Created {len(paragraphs)} narration blocks.")
                    st.rerun()
            except ValueError as exc:
                st.error(str(exc))

    with paste_tab:
        pasted = st.text_area(
            "Paste a script with blank lines between paragraphs",
            height=180,
            key="pasted_script",
        )
        if st.button("Create blocks from pasted script", disabled=not pasted.strip(), use_container_width=True):
            paragraphs = split_paragraphs(pasted)
            reset_project(paragraphs)
            st.success(f"Created {len(paragraphs)} narration blocks.")
            st.rerun()


def render_project_controls() -> None:
    st.subheader("2. Set the project voice and pronunciations")
    left, right = st.columns([1, 2])
    with left:
        st.session_state.voice = st.selectbox(
            "Voice",
            VOICES,
            index=VOICES.index(st.session_state.voice),
            help="The selected voice is used for every narration block.",
        )
        st.caption("Model: `gpt-4o-mini-tts`")

    with right:
        initial = pd.DataFrame(
            [
                {"Term": item["term"], "Pronunciation": item["pronunciation"]}
                for item in st.session_state.pronunciations
            ],
            columns=["Term", "Pronunciation"],
        )
        edited = st.data_editor(
            initial,
            num_rows="dynamic",
            hide_index=True,
            use_container_width=True,
            column_config={
                "Term": st.column_config.TextColumn("Term", help="Example: WCAG"),
                "Pronunciation": st.column_config.TextColumn(
                    "Say it like", help="Example: wuh-KAG or W-C-A-G"
                ),
            },
            key="pronunciation_editor",
        )
        st.session_state.pronunciations = normalized_pronunciations(edited)
        st.caption("These instructions are applied consistently whenever a block is generated.")


def generate_block_audio(block: dict, api_key: str) -> None:
    block["audio"] = generate_speech(
        api_key=api_key,
        text=block["text"],
        voice=st.session_state.voice,
        tone=block["tone"],
        speed=block["pace"],
        pronunciations=st.session_state.pronunciations,
    )
    block["generated_fingerprint"] = block_fingerprint(
        block, st.session_state.voice, st.session_state.pronunciations
    )
    block["approved"] = False
    st.session_state.final_audio = None
    st.session_state.final_audio_fingerprint = None


def render_block(block: dict, position: int, api_key: str | None) -> str | None:
    block_id = block["id"]
    with st.container(border=True):
        title_col, delete_col = st.columns([8, 1])
        title_col.markdown(f"#### Narration block {position}")
        delete_clicked = delete_col.button(
            "Delete", key=f"delete_{block_id}", help="Remove this narration block"
        )

        block["text"] = st.text_area(
            "Spoken text",
            value=block["text"],
            height=140,
            key=f"text_{block_id}",
        ).strip()

        tone_col, pace_col, pause_col = st.columns(3)
        block["tone"] = tone_col.selectbox(
            "Delivery tone",
            TONES,
            index=TONES.index(block["tone"]),
            key=f"tone_{block_id}",
        )
        block["pace"] = pace_col.slider(
            "Speaking pace",
            min_value=0.5,
            max_value=2.0,
            value=float(block["pace"]),
            step=0.05,
            key=f"pace_{block_id}",
        )
        block["pause"] = pause_col.number_input(
            "Pause after block (seconds)",
            min_value=0.0,
            max_value=10.0,
            value=float(block["pause"]),
            step=0.25,
            key=f"pause_{block_id}",
        )

        current_fingerprint = block_fingerprint(
            block, st.session_state.voice, st.session_state.pronunciations
        )
        audio_is_current = bool(
            block["audio"] and block["generated_fingerprint"] == current_fingerprint
        )
        approve_key = f"approve_{block_id}"
        if not audio_is_current:
            block["approved"] = False
            if approve_key in st.session_state:
                st.session_state[approve_key] = False

        action_col, status_col = st.columns([1, 2])
        generate_label = "Regenerate audio" if block["audio"] else "Generate audio"
        if action_col.button(
            generate_label,
            key=f"generate_{block_id}",
            disabled=not api_key or not block["text"],
            use_container_width=True,
        ):
            try:
                with st.spinner(f"Generating block {position}…"):
                    generate_block_audio(block, api_key)
                st.rerun()
            except SpeechGenerationError as exc:
                st.error(str(exc))

        if audio_is_current:
            status_col.success("Audio matches the current text and settings.")
        elif block["audio"]:
            status_col.warning("Audio is out of date. Regenerate this block before approval.")
        else:
            status_col.info("This block has not been generated yet.")

        if block["audio"]:
            st.audio(block["audio"], format="audio/mp3")

        block["approved"] = st.checkbox(
            "Approve this block for the final voiceover",
            value=bool(block["approved"]),
            key=approve_key,
            disabled=not audio_is_current,
        )

    return block_id if delete_clicked else None


def render_blocks(api_key: str | None) -> None:
    st.subheader("3. Edit, generate, and approve narration blocks")
    if not st.session_state.blocks:
        st.info("Add a script above to create editable narration blocks.")
        return

    stale_blocks = []
    for block in st.session_state.blocks:
        fingerprint = block_fingerprint(block, st.session_state.voice, st.session_state.pronunciations)
        if not block["audio"] or block["generated_fingerprint"] != fingerprint:
            stale_blocks.append(block)

    controls_left, controls_right = st.columns([2, 1])
    controls_left.caption(
        f"{len(st.session_state.blocks)} blocks · {len(stale_blocks)} need generation"
    )
    if controls_right.button(
        "Generate all needed blocks",
        disabled=not api_key or not stale_blocks,
        use_container_width=True,
    ):
        progress = st.progress(0, text="Generating narration blocks…")
        try:
            for index, block in enumerate(stale_blocks, start=1):
                generate_block_audio(block, api_key)
                progress.progress(index / len(stale_blocks), text=f"Generated {index} of {len(stale_blocks)}")
            st.rerun()
        except SpeechGenerationError as exc:
            st.error(str(exc))

    delete_id = None
    for position, block in enumerate(st.session_state.blocks, start=1):
        requested = render_block(block, position, api_key)
        delete_id = delete_id or requested

    if delete_id:
        st.session_state.blocks = [
            block for block in st.session_state.blocks if block["id"] != delete_id
        ]
        st.session_state.final_audio = None
        st.rerun()

    if st.button("Add an empty narration block", use_container_width=True):
        st.session_state.blocks.append(new_block())
        st.rerun()


def render_final_voiceover() -> None:
    st.subheader("4. Assemble the final voiceover")
    blocks = st.session_state.blocks
    ready = bool(blocks) and all(
        block["approved"]
        and block["audio"]
        and block["generated_fingerprint"]
        == block_fingerprint(block, st.session_state.voice, st.session_state.pronunciations)
        for block in blocks
    )
    current_final_fingerprint = final_fingerprint(blocks) if ready else None

    if not ready:
        st.info("Generate and approve every current narration block to enable final assembly.")

    if st.button("Assemble final MP3", disabled=not ready, type="primary", use_container_width=True):
        try:
            with st.spinner("Combining blocks and timed pauses…"):
                st.session_state.final_audio = assemble_voiceover(
                    [(block["audio"], block["pause"]) for block in blocks]
                )
                st.session_state.final_audio_fingerprint = current_final_fingerprint
            st.success("The final voiceover is ready.")
        except AudioAssemblyError as exc:
            st.error(str(exc))

    final_is_current = bool(
        ready
        and st.session_state.final_audio
        and st.session_state.final_audio_fingerprint == current_final_fingerprint
    )
    if final_is_current:
        st.audio(st.session_state.final_audio, format="audio/mp3")
        st.download_button(
            "Download final voiceover",
            data=st.session_state.final_audio,
            file_name="voiceover.mp3",
            mime="audio/mpeg",
            use_container_width=True,
        )


initialize_state()

st.title("Editable Voiceover Generator")
st.write(
    "Turn a script into a section-by-section voiceover, correct only what needs correction, "
    "and assemble the approved sections into one MP3."
)
st.warning(
    "AI-generated voice disclosure: Audio produced by this application is generated by artificial intelligence."
)

api_key = get_api_key()
if not api_key:
    st.error(
        "OpenAI API access is not configured. Set `OPENAI_API_KEY` in the server environment "
        "or Streamlit secrets. The app never asks users to enter the key in the browser."
    )

render_script_import()
st.divider()
render_project_controls()
st.divider()
render_blocks(api_key)
st.divider()
render_final_voiceover()
