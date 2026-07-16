# Editable Voiceover Generator

A Streamlit application that turns a DOCX, TXT, or pasted script into editable narration blocks. Each block can use its own expressive delivery preset, performance direction, pace, and trailing pause. Blocks are generated and approved independently, then assembled into one downloadable MP3.

The application supports OpenAI's `gpt-4o-mini-tts` model and ElevenLabs Text to Speech. ElevenLabs users can choose Multilingual v2, Eleven v3, or Flash v2.5 and load the premade, cloned, or workspace voices available to their account. Generated audio is clearly disclosed as AI-generated in the interface.

## Features

- DOCX and TXT upload, plus pasted-script input
- Automatic paragraph-based narration blocks
- Detailed natural-delivery presets with varied cadence, emphasis, and emotional direction
- OpenAI or ElevenLabs provider selection per project
- Secure loading and preview of voices from the configured ElevenLabs account
- Project-wide narration context plus optional per-block performance direction
- Editable text, prompt-guided speaking pace, and timed pauses
- Project-wide pronunciation instructions
- Lesson-position awareness for openings, transitions, and conclusions
- Section-level generation, regeneration, preview, and approval
- Stale-audio detection when text or settings change
- Loudness-normalized final MP3 assembly with subtle joins and download
- Server-side API key configuration only

## Local setup

Requirements: Python 3.11 or newer, an OpenAI and/or ElevenLabs API key, and FFmpeg.

1. Clone the repository and enter it.
2. Create and activate a virtual environment:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. Install Python dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

4. Install FFmpeg and ensure `ffmpeg` is available on `PATH`. On Windows, one option is `winget install Gyan.FFmpeg`.
5. Configure one or both provider keys using either method below.

   Environment variable:

   ```powershell
   $env:OPENAI_API_KEY = "sk-..."
   $env:ELEVENLABS_API_KEY = "..."
   ```

   Or copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and replace the placeholder. The real secrets file is ignored by Git.

6. Start the app:

   ```powershell
   streamlit run app.py
   ```

## Using the app

1. Upload a DOCX/TXT file or paste a script. Blank-line-separated TXT/pasted paragraphs and non-empty DOCX paragraphs become narration blocks.
2. Choose OpenAI or ElevenLabs. For ElevenLabs, select a model, load the voices available to the configured account, and preview a voice.
3. Describe the narrator and audience, then add recurring pronunciation guidance such as `WCAG` → `W-C-A-G`.
4. Edit each block, choose an expressive delivery preset, optionally add block-specific performance direction, and set its pace and pause. Written directions are supported by OpenAI and Eleven v3; Eleven v3 converts them to audio tags.
5. Generate and preview each block. OpenAI receives lesson-position direction, while ElevenLabs receives the neighboring paragraph text through its continuity controls.
6. Approve each current block. Editing text, provider, model, voice, delivery, pace, context, block position, or pronunciation guidance makes affected audio stale and requires regeneration.
7. Assemble, preview, and download the loudness-normalized final MP3.

Long visible narration blocks are split into smaller API requests automatically and reassembled. See the official [OpenAI speech API](https://platform.openai.com/docs/api-reference/audio/createSpeech) and [ElevenLabs model guide](https://elevenlabs.io/docs/overview/models) for current provider limits and capabilities.

## Deploying to Streamlit Community Cloud

1. Push this repository to GitHub.
2. In Streamlit Community Cloud, create an app that points to `app.py`.
3. Add one or both secrets in the app's **Settings → Secrets** panel:

   ```toml
   OPENAI_API_KEY = "sk-..."
   ELEVENLABS_API_KEY = "..."
   ```

4. Deploy. `packages.txt` tells the platform to install FFmpeg for MP3 assembly.

Do not put API keys in source code, a committed `.env` file, or a browser-side input. API usage is billed to the selected provider account, so production deployments should use appropriate budgets and access controls.

## Validation

Run the automated tests and compile checks:

```powershell
python -m pytest
python -m compileall app.py voiceover tests
```

## Architecture

- `app.py` — Streamlit UI and session state
- `voiceover/core.py` — parsing, chunking, instructions, and stale-state fingerprints
- `voiceover/tts.py` — OpenAI speech generation
- `voiceover/elevenlabs.py` — ElevenLabs voice discovery and speech generation
- `voiceover/audio.py` — MP3 concatenation and timed silence
- `tests/test_core.py` — unit coverage for non-network behavior
