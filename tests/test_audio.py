import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from voiceover.audio import assemble_voiceover


def test_assemble_voiceover_builds_normalized_crossfade_filter(monkeypatch):
    captured: dict[str, list[str]] = {}

    monkeypatch.setattr(shutil, "which", lambda _: "ffmpeg")

    def fake_run(command, **_kwargs):
        captured["command"] = command
        Path(command[-1]).write_bytes(b"assembled audio")
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = assemble_voiceover([(b"first", 0.5), (b"second", 0.0)])
    filter_value = captured["command"][captured["command"].index("-filter_complex") + 1]

    assert result == b"assembled audio"
    assert "loudnorm=I=-16:TP=-1.5:LRA=7" in filter_value
    assert "acrossfade=d=0.02:c1=tri:c2=tri" in filter_value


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
