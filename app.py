from __future__ import annotations

import os
import uuid

import pandas as pd
import streamlit as st

from voiceover.audio import AudioAssemblyError, assemble_voiceover
from voiceover.core import (
    TONES,
    TONE_PROMPTS,
    VOICES,
    block_fingerprint,
    final_fingerprint,
    parse_uploaded_script,
    split_paragraphs,
)
from voiceover.elevenlabs import (
    MODELS as ELEVENLABS_MODELS,
    ElevenLabsError,
    generate_speech as generate_elevenlabs_speech,
    list_voices as list_elevenlabs_voices,
)
from voiceover.tts import SpeechGenerationError, generate_speech as generate_openai_speech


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
        "performance_direction": "",
        "pause": 0.5,
        "audio": None,
        "generated_fingerprint": None,
        "approved": False,
    }


def initialize_state() -> None:
    defaults = {
        "blocks": [],
        "pronunciations": [],
        "provider": "OpenAI",
        "voice": "marin",
        "elevenlabs_model": "eleven_multilingual_v2",
        "elevenlabs_voice_id": None,
        "elevenlabs_voices": [],
        "project_direction": (
            "An experienced online course facilitator speaking directly to one learner. "
            "Keep the delivery human, engaging, and easy to follow."
        ),
        "final_audio": None,
        "final_audio_fingerprint": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def get_api_key(name: str) -> str | None:
    try:
        secret_key = st.secrets.get(name)
    except (FileNotFoundError, KeyError):
        secret_key = None
    return secret_key or os.getenv(name)


def reset_project(paragraphs: list[str]) -> None:
    # Remove old widget state because block IDs and their widgets are replaced.
    for key in list(st.session_state):
        if key.startswith(
            ("text_", "tone_", "pace_", "pause_", "performance_", "approve_")
        ):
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


def render_project_controls(api_keys: dict[str, str | None]) -> None:
    st.subheader("2. Set the narration style and pronunciations")
    left, right = st.columns([1, 2])
    with left:
        st.session_state.provider = st.selectbox(
            "Speech provider",
            ["OpenAI", "ElevenLabs"],
            index=["OpenAI", "ElevenLabs"].index(st.session_state.provider),
        )

        if st.session_state.provider == "OpenAI":
            st.session_state.voice = st.selectbox(
                "Voice",
                VOICES,
                index=VOICES.index(st.session_state.voice),
                format_func=lambda voice: (
                    f"{voice.title()} — recommended"
                    if voice in {"marin", "cedar"}
                    else voice.title()
                ),
                help="The selected voice is used for every narration block.",
            )
            st.caption("Model: `gpt-4o-mini-tts`")
        else:
            model_ids = list(ELEVENLABS_MODELS)
            st.session_state.elevenlabs_model = st.selectbox(
                "ElevenLabs model",
                model_ids,
                index=model_ids.index(st.session_state.elevenlabs_model),
                format_func=lambda model_id: ELEVENLABS_MODELS[model_id],
            )
            if st.session_state.elevenlabs_model == "eleven_v3":
                st.caption(
                    "Eleven v3 can use the tone preset and block direction as expressive audio tags."
                )

            if not api_keys["ElevenLabs"]:
                st.warning("Add `ELEVENLABS_API_KEY` to Streamlit secrets to load voices.")
            elif st.button(
                "Load or refresh ElevenLabs voices", use_container_width=True
            ):
                try:
                    with st.spinner("Loading ElevenLabs voices…"):
                        st.session_state.elevenlabs_voices = list_elevenlabs_voices(
                            api_keys["ElevenLabs"]
                        )
                    available_ids = {
                        voice["voice_id"] for voice in st.session_state.elevenlabs_voices
                    }
                    if st.session_state.elevenlabs_voice_id not in available_ids:
                        st.session_state.elevenlabs_voice_id = (
                            st.session_state.elevenlabs_voices[0]["voice_id"]
                            if st.session_state.elevenlabs_voices
                            else None
                        )
                    st.rerun()
                except ElevenLabsError as exc:
                    st.error(str(exc))

            voices = st.session_state.elevenlabs_voices
            if voices:
                voice_ids = [voice["voice_id"] for voice in voices]
                if st.session_state.elevenlabs_voice_id not in voice_ids:
                    st.session_state.elevenlabs_voice_id = voice_ids[0]
                voices_by_id = {voice["voice_id"]: voice for voice in voices}
                st.session_state.elevenlabs_voice_id = st.selectbox(
                    "ElevenLabs voice",
                    voice_ids,
                    index=voice_ids.index(st.session_state.elevenlabs_voice_id),
                    format_func=lambda voice_id: (
                        f"{voices_by_id[voice_id]['name']}"
                        f" — {voices_by_id[voice_id].get('category', 'voice')}"
                    ),
                )
                selected_voice = voices_by_id[st.session_state.elevenlabs_voice_id]
                if selected_voice.get("description"):
                    st.caption(selected_voice["description"])
                if selected_voice.get("preview_url"):
                    st.audio(selected_voice["preview_url"])
            elif api_keys["ElevenLabs"]:
                st.info("Load your ElevenLabs voices to choose one.")

        st.session_state.project_direction = st.text_area(
            "Project narration direction",
            value=st.session_state.project_direction,
            height=120,
            help=(
                "Describe the narrator, audience, and overall performance. This direction is applied "
                "to every block."
            ),
        ).strip()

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


def active_voice_identity() -> str:
    if st.session_state.provider == "OpenAI":
        return f"openai:gpt-4o-mini-tts:{st.session_state.voice}"
    return (
        f"elevenlabs:{st.session_state.elevenlabs_model}:"
        f"{st.session_state.elevenlabs_voice_id or 'no-voice'}"
    )


def current_block_fingerprint(block: dict, position: int, total_blocks: int) -> str:
    generation_context = ""
    if st.session_state.provider == "ElevenLabs":
        blocks = st.session_state.blocks
        previous_text = blocks[position - 2]["text"] if position > 1 else ""
        next_text = blocks[position]["text"] if position < total_blocks else ""
        generation_context = f"previous:{previous_text}\nnext:{next_text}"
    return block_fingerprint(
        block,
        active_voice_identity(),
        st.session_state.pronunciations,
        project_direction=st.session_state.project_direction,
        generation_context=generation_context,
        position=position,
        total_blocks=total_blocks,
    )


def generate_block_audio(block: dict, api_key: str, position: int, total_blocks: int) -> None:
    if st.session_state.provider == "OpenAI":
        block["audio"] = generate_openai_speech(
            api_key=api_key,
            text=block["text"],
            voice=st.session_state.voice,
            tone=block["tone"],
            speed=block["pace"],
            pronunciations=st.session_state.pronunciations,
            project_direction=st.session_state.project_direction,
            performance_direction=block.get("performance_direction", ""),
            position=position,
            total_blocks=total_blocks,
        )
    else:
        blocks = st.session_state.blocks
        previous_text = blocks[position - 2]["text"] if position > 1 else ""
        next_text = blocks[position]["text"] if position < total_blocks else ""
        block["audio"] = generate_elevenlabs_speech(
            api_key=api_key,
            text=block["text"],
            voice_id=st.session_state.elevenlabs_voice_id,
            model_id=st.session_state.elevenlabs_model,
            tone=block["tone"],
            speed=block["pace"],
            pronunciations=st.session_state.pronunciations,
            performance_direction=block.get("performance_direction", ""),
            previous_text=previous_text,
            next_text=next_text,
        )
    block["generated_fingerprint"] = current_block_fingerprint(block, position, total_blocks)
    block["approved"] = False
    st.session_state.final_audio = None
    st.session_state.final_audio_fingerprint = None


def render_block(
    block: dict, position: int, total_blocks: int, api_key: str | None
) -> str | None:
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
        pace_min, pace_max = (
            (0.7, 1.2) if st.session_state.provider == "ElevenLabs" else (0.5, 2.0)
        )
        block["pace"] = min(pace_max, max(pace_min, float(block["pace"])))
        block["pace"] = pace_col.slider(
            "Speaking pace",
            min_value=pace_min,
            max_value=pace_max,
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

        st.caption(TONE_PROMPTS[block["tone"]])
        block["performance_direction"] = st.text_area(
            "Direction for this block (OpenAI and Eleven v3, optional)",
            value=block.get("performance_direction", ""),
            height=80,
            max_chars=300,
            placeholder="Example: Sound genuinely excited here, but not promotional.",
            help="Add emphasis, emotion, or transition guidance specific to this paragraph.",
            key=f"performance_{block_id}",
        ).strip()

        current_fingerprint = current_block_fingerprint(block, position, total_blocks)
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
                    generate_block_audio(block, api_key, position, total_blocks)
                st.rerun()
            except (SpeechGenerationError, ElevenLabsError) as exc:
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

    total_blocks = len(st.session_state.blocks)
    stale_blocks: list[tuple[int, dict]] = []
    for position, block in enumerate(st.session_state.blocks, start=1):
        fingerprint = current_block_fingerprint(block, position, total_blocks)
        if not block["audio"] or block["generated_fingerprint"] != fingerprint:
            stale_blocks.append((position, block))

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
            for index, (position, block) in enumerate(stale_blocks, start=1):
                generate_block_audio(block, api_key, position, total_blocks)
                progress.progress(index / len(stale_blocks), text=f"Generated {index} of {len(stale_blocks)}")
            st.rerun()
        except (SpeechGenerationError, ElevenLabsError) as exc:
            st.error(str(exc))

    delete_id = None
    for position, block in enumerate(st.session_state.blocks, start=1):
        requested = render_block(block, position, total_blocks, api_key)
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
    total_blocks = len(blocks)
    ready = bool(blocks) and all(
        block["approved"]
        and block["audio"]
        and block["generated_fingerprint"]
        == current_block_fingerprint(block, position, total_blocks)
        for position, block in enumerate(blocks, start=1)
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

api_keys = {
    "OpenAI": get_api_key("OPENAI_API_KEY"),
    "ElevenLabs": get_api_key("ELEVENLABS_API_KEY"),
}

render_script_import()
st.divider()
render_project_controls(api_keys)
api_key = api_keys[st.session_state.provider]
if not api_key:
    secret_name = (
        "OPENAI_API_KEY"
        if st.session_state.provider == "OpenAI"
        else "ELEVENLABS_API_KEY"
    )
    st.error(
        f"{st.session_state.provider} API access is not configured. Set `{secret_name}` in the "
        "server environment or Streamlit secrets. The app never asks users to enter keys in the browser."
    )
elif (
    st.session_state.provider == "ElevenLabs"
    and not st.session_state.elevenlabs_voice_id
):
    api_key = None
    st.info("Load and choose an ElevenLabs voice before generating narration.")
st.divider()
render_blocks(api_key)
st.divider()
render_final_voiceover()
