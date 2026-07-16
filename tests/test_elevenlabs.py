from __future__ import annotations

from voiceover.elevenlabs import apply_pronunciations, generate_speech, list_voices


class FakeResponse:
    def __init__(self, payload=None, *, content=b"", ok=True, status_code=200):
        self._payload = payload or {}
        self.content = content
        self.ok = ok
        self.status_code = status_code
        self.text = ""

    def json(self):
        return self._payload


def test_apply_pronunciations_replaces_complete_terms_case_insensitively():
    result = apply_pronunciations(
        "WCAG and wcagmatic are different.",
        [{"term": "WCAG", "pronunciation": "W-C-A-G"}],
    )
    assert result == "W-C-A-G and wcagmatic are different."


def test_list_voices_uses_pagination_and_sorts(monkeypatch):
    responses = iter(
        [
            FakeResponse(
                {
                    "voices": [{"voice_id": "2", "name": "Zara"}],
                    "has_more": True,
                    "next_page_token": "next",
                }
            ),
            FakeResponse(
                {
                    "voices": [{"voice_id": "1", "name": "Alex"}],
                    "has_more": False,
                }
            ),
        ]
    )
    calls = []

    def fake_get(*args, **kwargs):
        calls.append((args, kwargs))
        return next(responses)

    monkeypatch.setattr("voiceover.elevenlabs.requests.get", fake_get)

    voices = list_voices("secret")

    assert [voice["name"] for voice in voices] == ["Alex", "Zara"]
    assert calls[1][1]["params"]["next_page_token"] == "next"
    assert calls[0][1]["headers"] == {"xi-api-key": "secret"}


def test_generate_v3_speech_sends_tags_context_settings_and_pronunciation(monkeypatch):
    captured = {}

    def fake_post(*args, **kwargs):
        captured.update(kwargs)
        return FakeResponse(content=b"mp3 audio")

    monkeypatch.setattr("voiceover.elevenlabs.requests.post", fake_post)

    result = generate_speech(
        api_key="secret",
        text="Welcome to WCAG.",
        voice_id="voice-123",
        model_id="eleven_v3",
        tone="Warm and encouraging",
        speed=1.5,
        pronunciations=[{"term": "WCAG", "pronunciation": "W-C-A-G"}],
        performance_direction="sound delighted, but not promotional",
        previous_text="Earlier lesson.",
        next_text="Next lesson.",
    )

    payload = captured["json"]
    assert result == b"mp3 audio"
    assert payload["text"].startswith("[warmly] [sound delighted")
    assert "W-C-A-G" in payload["text"]
    assert payload["previous_text"] == "Earlier lesson."
    assert payload["next_text"] == "Next lesson."
    assert payload["voice_settings"]["speed"] == 1.2
    assert "use_speaker_boost" not in payload["voice_settings"]
    assert captured["headers"]["xi-api-key"] == "secret"
