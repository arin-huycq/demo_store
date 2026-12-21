import pytest


def test_import_without_api_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_EMBEDDING_API_KEY", raising=False)

    import demo_store_chatbot

    assert demo_store_chatbot.__version__
