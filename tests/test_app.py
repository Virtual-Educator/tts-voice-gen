from streamlit.testing.v1 import AppTest


def test_app_starts_without_runtime_exceptions():
    app = AppTest.from_file("app.py", default_timeout=10)
    app.run()
    assert not app.exception
    assert app.title[0].value == "Editable Voiceover Generator"
    assert any("AI-generated voice disclosure" in warning.value for warning in app.warning)
