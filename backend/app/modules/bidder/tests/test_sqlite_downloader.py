# Owner: Vishal | Module: Bidder Data Pipeline
"""Unit tests for controlled resumable SQLite downloader (mocked HTTP transport, zero real downloads)."""

import hashlib
import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.modules.bidder.pipeline.config import SqliteDownloadConfig
from app.modules.bidder.pipeline.sqlite_downloader import (
    InsufficientDiskSpaceError,
    IntegrityVerificationError,
    check_disk_space,
    download_sqlite_database,
    verify_file_integrity,
)


def _mock_resolver_for(payload: bytes, filename: str = "synthetic_aoc.db"):
    sha = hashlib.sha256(payload).hexdigest()

    def _resolve(_dataset_id: str, _target_key: str) -> tuple[str, str, int, str]:
        return f"https://example.invalid/{filename}", filename, len(payload), sha

    return _resolve


def test_download_sqlite_resumes_from_partial_range_and_verifies_sha256(tmp_path: Path) -> None:
    payload = b"SQLite format 3\x00" + (b"ABCD1234" * 64)
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir(parents=True)
    part_file = raw_dir / "synthetic_aoc.db.part"
    split_at = 128
    part_file.write_bytes(payload[:split_at])

    seen_ranges: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        rng = request.headers.get("Range")
        seen_ranges.append(rng)
        assert rng == f"bytes={split_at}-"
        return httpx.Response(
            status_code=206,
            headers={"Content-Range": f"bytes {split_at}-{len(payload) - 1}/{len(payload)}"},
            content=payload[split_at:],
        )

    transport = httpx.MockTransport(handler)
    cfg = SqliteDownloadConfig(
        target_key="aoc",
        raw_dir=raw_dir,
        chunk_bytes=64,
        min_free_bytes_buffer=0,
    )
    result = download_sqlite_database(
        cfg,
        asset_resolver=_mock_resolver_for(payload),
        client_factory=lambda: httpx.Client(transport=transport),
    )

    assert seen_ranges == [f"bytes={split_at}-"]
    assert result["status"] == "downloaded"
    assert result["verified_size"] is True
    assert result["verified_sha256"] is True
    dest = raw_dir / "synthetic_aoc.db"
    assert dest.exists()
    assert not part_file.exists()
    assert dest.read_bytes() == payload

    state = json.loads((raw_dir / "synthetic_aoc.db.download.json").read_text(encoding="utf-8"))
    assert state["status"] == "completed"


def test_download_sqlite_retries_interrupted_stream_and_recovers(tmp_path: Path) -> None:
    payload = b"0123456789" * 40
    raw_dir = tmp_path / "raw_retry"
    call_count = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        call_count["n"] += 1
        if call_count["n"] == 1:
            raise httpx.ReadTimeout("Simulated mid-stream timeout", request=request)
        return httpx.Response(status_code=200, content=payload)

    transport = httpx.MockTransport(handler)
    cfg = SqliteDownloadConfig(
        target_key="tenders",
        raw_dir=raw_dir,
        chunk_bytes=64,
        max_retries=2,
        backoff_seconds=0.1,
        min_free_bytes_buffer=0,
    )
    result = download_sqlite_database(
        cfg,
        asset_resolver=_mock_resolver_for(payload, "synthetic_tenders.db"),
        client_factory=lambda: httpx.Client(transport=transport),
        sleep_fn=lambda _secs: None,
    )

    assert call_count["n"] == 2
    assert result["status"] == "downloaded"
    assert (raw_dir / "synthetic_tenders.db").read_bytes() == payload


def test_verify_file_integrity_detects_size_and_checksum_mismatch(tmp_path: Path) -> None:
    sample = tmp_path / "bad.db"
    sample.write_bytes(b"synthetic-bytes")

    with pytest.raises(IntegrityVerificationError, match="Size mismatch"):
        verify_file_integrity(sample, expected_size=999, expected_sha256=None)

    with pytest.raises(IntegrityVerificationError, match="SHA-256 mismatch"):
        verify_file_integrity(sample, expected_size=len(b"synthetic-bytes"), expected_sha256="0" * 64)


def test_check_disk_space_raises_when_insufficient(monkeypatch: Any, tmp_path: Path) -> None:
    class FakeUsage:
        total = 1000
        used = 900
        free = 100

    monkeypatch.setattr("app.modules.bidder.pipeline.sqlite_downloader.shutil.disk_usage", lambda _p: FakeUsage())
    with pytest.raises(InsufficientDiskSpaceError):
        check_disk_space(tmp_path, remaining_bytes=500, buffer_bytes=100)
