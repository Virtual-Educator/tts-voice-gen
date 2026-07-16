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
            inputs: list[tuple[int, int | None]] = []
            input_index = 0

            for position, (audio_bytes, pause_seconds) in enumerate(parts):
                audio_path = root / f"block-{position}.mp3"
                audio_path.write_bytes(audio_bytes)
                command.extend(["-i", str(audio_path)])
                audio_input = input_index
                input_index += 1

                silence_input = None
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
                    silence_input = input_index
                    input_index += 1
                inputs.append((audio_input, silence_input))

            filter_steps = []
            segment_labels = []
            for index, (audio_input, silence_input) in enumerate(inputs):
                block_label = f"block{index}"
                filter_steps.append(
                    f"[{audio_input}:a]aresample=44100,"
                    "aformat=sample_fmts=fltp:channel_layouts=stereo,"
                    f"loudnorm=I=-16:TP=-1.5:LRA=7[{block_label}]"
                )
                segment_label = f"segment{index}"
                if silence_input is not None:
                    pause_label = f"pause{index}"
                    filter_steps.append(
                        f"[{silence_input}:a]aresample=44100,"
                        "aformat=sample_fmts=fltp:channel_layouts=stereo"
                        f"[{pause_label}]"
                    )
                    filter_steps.append(
                        f"[{block_label}][{pause_label}]concat=n=2:v=0:a=1[{segment_label}]"
                    )
                else:
                    filter_steps.append(f"[{block_label}]anull[{segment_label}]")
                segment_labels.append(segment_label)

            current_label = segment_labels[0]
            for index, next_label in enumerate(segment_labels[1:], start=1):
                joined_label = f"join{index}"
                filter_steps.append(
                    f"[{current_label}][{next_label}]"
                    f"acrossfade=d=0.02:c1=tri:c2=tri[{joined_label}]"
                )
                current_label = joined_label
            filter_steps.append(f"[{current_label}]anull[out]")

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
