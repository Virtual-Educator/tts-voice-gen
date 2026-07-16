from streamlit.testing.v1 import AppTest


def test_app_starts_without_runtime_exceptions():
    app = AppTest.from_file("app.py", default_timeout=10)
    app.run()
    assert not app.exception
    assert app.title[0].value == "Editable Voiceover Generator"
    assert any("AI-generated voice disclosure" in warning.value for warning in app.warning)
    assert "ElevenLabs" in app.selectbox[0].options


def test_elevenlabs_provider_explains_missing_server_key():
    app = AppTest.from_file("app.py", default_timeout=10)
    app.run()
    app.selectbox[0].select("ElevenLabs").run()

    assert not app.exception
    assert any("ELEVENLABS_API_KEY" in warning.value for warning in app.warning)
    assert any("ELEVENLABS_API_KEY" in error.value for error in app.error)
