from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path


class AudioAssemblyError(RuntimeError):
    pass


def assemble_voiceover(parts: list[tuple[bytes, float]]) -> bytes:
    if not parts:
        raise AudioAssemblyError("There are no generated narration blocks to assemble.")

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise AudioAssemblyError(
            "The MP3 could not be assembled because FFmpeg is not installed or is not available on PATH."
        )

    for index, (audio_bytes, _) in enumerate(parts):
        if not audio_bytes:
            raise AudioAssemblyError(f"Narration block {index + 1} has no audio.")

    try:
        with tempfile.TemporaryDirectory(prefix="voiceover-") as temp_dir:
            root = Path(temp_dir)
            command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]
            input_labels: list[str] = []
            input_index = 0

            for position, (audio_bytes, pause_seconds) in enumerate(parts):
                audio_path = root / f"block-{position}.mp3"
                audio_path.write_bytes(audio_bytes)
                command.extend(["-i", str(audio_path)])
                input_labels.append(f"[{input_index}:a]")
                input_index += 1

                if pause_seconds > 0 and position < len(parts) - 1:
                    command.extend(
                        [
                            "-f",
                            "lavfi",
                            "-t",
                            str(float(pause_seconds)),
                            "-i",
                            "anullsrc=r=44100:cl=stereo",
                        ]
                    )
                    input_labels.append(f"[{input_index}:a]")
                    input_index += 1

            normalized_labels = []
            filter_steps = []
            for index, label in enumerate(input_labels):
                normalized = f"a{index}"
                filter_steps.append(
                    f"{label}aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[{normalized}]"
                )
                normalized_labels.append(f"[{normalized}]")
            filter_steps.append(
                f"{''.join(normalized_labels)}concat=n={len(normalized_labels)}:v=0:a=1[out]"
            )

            output_path = root / "voiceover.mp3"
            command.extend(
                [
                    "-filter_complex",
                    ";".join(filter_steps),
                    "-map",
                    "[out]",
                    "-c:a",
                    "libmp3lame",
                    "-b:a",
                    "192k",
                    str(output_path),
                ]
            )
            result = subprocess.run(command, capture_output=True, text=True, check=False)
            if result.returncode != 0:
                detail = result.stderr.strip() or "FFmpeg exited with an unknown error."
                raise AudioAssemblyError(f"The MP3 could not be assembled: {detail}")
            return output_path.read_bytes()
    except AudioAssemblyError:
        raise
    except Exception as exc:
        raise AudioAssemblyError(
            f"The MP3 could not be assembled. Technical detail: {exc}"
        ) from exc
