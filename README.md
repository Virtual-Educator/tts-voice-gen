# Editable Voiceover Generator

A Streamlit application that turns a DOCX, TXT, or pasted script into editable narration blocks. Each block can use its own tone, pace, and trailing pause. Blocks are generated and approved independently, then assembled into one downloadable MP3.

The application uses OpenAI's `gpt-4o-mini-tts` model and follows the current [OpenAI text-to-speech guide](https://developers.openai.com/api/docs/guides/text-to-speech). Generated audio is clearly disclosed as AI-generated in the interface.

## Features

- DOCX and TXT upload, plus pasted-script input
- Automatic paragraph-based narration blocks
- Editable text, delivery tone, speaking pace, and timed pauses
- Project-wide pronunciation instructions
- Section-level generation, regeneration, preview, and approval
- Stale-audio detection when text or settings change
- Final MP3 assembly and download
- Server-side API key configuration only

## Local setup

Requirements: Python 3.11 or newer, an OpenAI API key, and FFmpeg.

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
5. Configure the API key using either method below.

   Environment variable:

   ```powershell
   $env:OPENAI_API_KEY = "sk-..."
   ```

   Or copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and replace the placeholder. The real secrets file is ignored by Git.

6. Start the app:

   ```powershell
   streamlit run app.py
   ```

## Using the app

1. Upload a DOCX/TXT file or paste a script. Blank-line-separated TXT/pasted paragraphs and non-empty DOCX paragraphs become narration blocks.
2. Choose a project voice and add recurring pronunciation guidance such as `WCAG` → `W-C-A-G`.
3. Edit each block, set its tone, pace, and pause, then generate and preview it.
4. Approve each current block. Editing text, voice, tone, pace, or pronunciation guidance makes affected audio stale and requires regeneration.
5. Assemble, preview, and download the final MP3.

OpenAI currently limits an individual speech input to 4,096 characters. Long visible narration blocks are split into smaller API requests automatically and reassembled.

## Deploying to Streamlit Community Cloud

1. Push this repository to GitHub.
2. In Streamlit Community Cloud, create an app that points to `app.py`.
3. Add this secret in the app's **Settings → Secrets** panel:

   ```toml
   OPENAI_API_KEY = "sk-..."
   ```

4. Deploy. `packages.txt` tells the platform to install FFmpeg for MP3 assembly.

Do not put the API key in source code, a committed `.env` file, or a browser-side input. API usage is billed to the configured OpenAI project, so production deployments should also use appropriate project budgets and access controls.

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
- `voiceover/audio.py` — MP3 concatenation and timed silence
- `tests/test_core.py` — unit coverage for non-network behavior
