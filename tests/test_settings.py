from src.settings import KEY_NAMES, key_status


def test_key_status_does_not_expose_values(tmp_path, monkeypatch):
    for name in KEY_NAMES:
        monkeypatch.delenv(name, raising=False)
    (tmp_path / ".env").write_text("SEOUL_API_KEY=dummy-test-value\n", encoding="utf-8")
    assert key_status(tmp_path) == {
        "SEOUL_API_KEY": True,
        "DATA_GO_KR_API_KEY": False,
        "KAKAO_REST_API_KEY": False,
    }


def test_environment_overrides_dotenv(tmp_path, monkeypatch):
    monkeypatch.setenv("SEOUL_API_KEY", "dummy-override")
    assert key_status(tmp_path)["SEOUL_API_KEY"] is True
