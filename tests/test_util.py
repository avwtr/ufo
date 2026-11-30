import hashlib
from pathlib import Path

import pytest

from hrs import util


class Response:
    def __init__(self, body=b"payload", status=200):
        self.body = body
        self.status_code = status
        self.encoding = "utf-8"

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("HTTP error")

    def iter_content(self, chunk_size):
        yield self.body

    def close(self):
        pass


class Session:
    def __init__(self, response):
        self.response = response
        self.calls = 0

    def get(self, *args, **kwargs):
        self.calls += 1
        return self.response


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    cfg = {
        "budget": {
            "max_usd": 100.0,
            "usd_per_gb": 0.0,
            "usd_per_1k_req": 0.02,
            "hard_stop": True,
        },
        "net": {"timeout_s": 1, "retries": 2, "user_agent": "test"},
        "limits": {"max_bytes_per_file": 1000},
        "paths": {
            "db": str(tmp_path / "registry.sqlite"),
            "journal": str(tmp_path / "JOURNAL.md"),
        },
    }
    monkeypatch.setattr(util, "CONFIG", cfg)
    return tmp_path


def test_hash_verified_atomic_fetch(isolated):
    body = b"verified"
    expected = hashlib.sha256(body).hexdigest()
    dest = isolated / "file.pdf"
    status, nbytes = util.get(
        Session(Response(body)), "https://example.test/x", util.Ledger(),
        dest, expected
    )
    assert (status, nbytes) == ("ok", len(body))
    assert dest.read_bytes() == body
    assert not Path(f"{dest}.part").exists()


def test_hash_mismatch_removes_partial(isolated):
    dest = isolated / "file.pdf"
    status, _ = util.get(
        Session(Response()), "https://example.test/x", util.Ledger(),
        dest, "0" * 64
    )
    assert status == "hash_mismatch"
    assert not dest.exists()
    assert not Path(f"{dest}.part").exists()


def test_text_fetch_and_404(isolated):
    text, nbytes = util.get(
        Session(Response(b'{"ok": true}')), "https://example.test/data",
        util.Ledger()
    )
    assert text == '{"ok": true}'
    assert nbytes == 12
    assert util.get(
        Session(Response(status=404)), "https://example.test/missing",
        util.Ledger()
    ) == ("404", 0)


def test_budget_hard_stop(isolated):
    util.CONFIG["budget"]["max_usd"] = 0.00002
    with pytest.raises(util.BudgetExceeded):
        util.Ledger().charge("request", "blocked")
