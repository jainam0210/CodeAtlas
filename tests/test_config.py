from pathlib import Path

import pytest

from codeatlas.config import AppConfig


def test_paths_derive_from_home(tmp_path: Path) -> None:
    cfg = AppConfig(home=tmp_path)
    assert cfg.app_db == tmp_path / "app.db"
    assert cfg.index_db("flask-1a2b3c4d") == tmp_path / "repos" / "flask-1a2b3c4d" / "index.db"
    assert cfg.src_dir("flask-1a2b3c4d") == tmp_path / "repos" / "flask-1a2b3c4d" / "src"


def test_env_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CODEATLAS_HOME", str(tmp_path))
    monkeypatch.setenv("CODEATLAS_MAX_FILES", "10")
    cfg = AppConfig()
    assert cfg.home == tmp_path
    assert cfg.max_files == 10


def test_spec_defaults() -> None:
    cfg = AppConfig()
    assert cfg.host == "127.0.0.1"
    assert cfg.max_file_size_bytes == 1024 * 1024
    assert cfg.max_files == 20_000
    assert cfg.max_total_text_bytes == 200 * 1024 * 1024
    assert cfg.git_max_commits == 5_000
    assert cfg.graph_default_max_nodes == 300
    assert cfg.graph_hard_max_nodes == 2_000
    assert set(cfg.url_host_allowlist) == {"github.com", "gitlab.com", "bitbucket.org"}


@pytest.mark.parametrize("bad", ["../etc", "a/b", "", "UPPER", "-lead", "x" * 81, "a\x00b"])
def test_repo_dir_rejects_unsafe_ids(tmp_path: Path, bad: str) -> None:
    with pytest.raises(ValueError, match="invalid repo id"):
        AppConfig(home=tmp_path).repo_dir(bad)
