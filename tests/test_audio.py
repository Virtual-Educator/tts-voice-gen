import shutil
import subprocess

import pytest

from voiceover.audio import assemble_voiceover


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg is not installed")
def test_assemble_voiceover_adds_audio_and_pause(tmp_path):
    source = tmp_path / "tone.mp3"
    subprocess.run(
        [
            shutil.which("ffmpeg"),
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=0.05",
            "-y",
            str(source),
        ],
        check=True,
    )
    result = assemble_voiceover([(source.read_bytes(), 0.1), (source.read_bytes(), 0.0)])
    assert len(result) > len(source.read_bytes())
