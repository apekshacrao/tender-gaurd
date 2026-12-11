# Owner: Vishal | Module: Bidder Data Pipeline
"""Controlled, resumable Hugging Face SQLite downloader with size & SHA-256 verification."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
import logging
from pathlib import Path
import shutil
import time
from typing import Any, Callable, Optional

import httpx
from huggingface_hub import HfApi, hf_hub_url

from app.modules.bidder.pipeline.config import SOURCE_ASSETS, SqliteDownloadConfig

logger = logging.getLogger(__name__)


class InsufficientDiskSpaceError(RuntimeError):
    """Raised when local storage lacks enough free bytes for the requested download."""


class IntegrityVerificationError(RuntimeError):
    """Raised when downloaded file size or SHA-256 checksum mismatches expected metadata."""


@dataclass
class DownloadResult:
    """Result metadata returned after checking or downloading a SQLite asset."""

    target_key: str
    filename: str
    dest_path: str
    status: str
    bytes_downloaded: int
    expected_size_bytes: int
    verified_size: bool
    verified_sha256: bool
    sha256: Optional[str] = None


def check_disk_space(target_dir: Path, remaining_bytes: int, buffer_bytes: int) -> None:
    """Verify sufficient free disk space exists before starting or resuming a large download."""
    target_dir.mkdir(parents=True, exist_ok=True)
    usage = shutil.disk_usage(target_dir)
    needed = max(0, remaining_bytes) + max(0, buffer_bytes)
    if usage.free < needed:
        raise InsufficientDiskSpaceError(
            f"Insufficient disk space in {target_dir}: free={usage.free / (1024**3):.2f} GiB, "
            f"required={needed / (1024**3):.2f} GiB (remaining + buffer)."
        )


def compute_sha256_streaming(file_path: Path, chunk_bytes: int = 8 * 1024 * 1024) -> str:
    """Compute SHA-256 digest of a file without loading it into memory."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as fh:
        while True:
            buf = fh.read(chunk_bytes)
            if not buf:
                break
            hasher.update(buf)
    return hasher.hexdigest()


def verify_file_integrity(
    file_path: Path,
    expected_size: int,
    expected_sha256: Optional[str] = None,
    verify_sha256: bool = True,
    chunk_bytes: int = 8 * 1024 * 1024,
) -> tuple[bool, bool, Optional[str]]:
    """Verify exact byte length and optional SHA-256 checksum."""
    actual_size = file_path.stat().st_size
    if actual_size != expected_size:
        raise IntegrityVerificationError(
            f"Size mismatch for {file_path.name}: expected {expected_size} bytes, got {actual_size} bytes."
        )
    if not verify_sha256 or not expected_sha256:
        return True, False, None

    actual_sha = compute_sha256_streaming(file_path, chunk_bytes=chunk_bytes)
    if actual_sha.lower() != expected_sha256.lower():
        raise IntegrityVerificationError(
            f"SHA-256 mismatch for {file_path.name}: expected {expected_sha256}, got {actual_sha}."
        )
    return True, True, actual_sha


def resolve_remote_asset(dataset_id: str, target_key: str) -> tuple[str, str, int, Optional[str]]:
    """Return `(url, filename, expected_size_bytes, expected_sha256)` for a supported SQLite target."""
    if target_key not in SOURCE_ASSETS or target_key == "companies":
        raise ValueError(f"Unsupported SQLite target '{target_key}'. Expected 'aoc' or 'tenders'.")

    spec = SOURCE_ASSETS[target_key]
    url = hf_hub_url(dataset_id, spec.filename, repo_type="dataset")
    expected_size = spec.expected_size_bytes
    expected_sha = spec.expected_sha256

    try:
        api = HfApi()
        paths = api.get_paths_info(dataset_id, paths=[spec.filename], repo_type="dataset")
        if paths:
            remote = paths[0]
            if remote.size:
                expected_size = int(remote.size)
            lfs = getattr(remote, "lfs", None)
            if lfs and getattr(lfs, "sha256", None):
                expected_sha = str(lfs.sha256)
    except Exception as exc:
        logger.warning(
            "Could not refresh live Hub metadata for %s (%s); using verified spec metadata.",
            spec.filename,
            exc,
        )

    return url, spec.filename, expected_size, expected_sha


def _save_download_state(state_path: Path, payload: dict[str, Any]) -> None:
    tmp_path = state_path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp_path.replace(state_path)


def _parse_content_range_start(content_range: Optional[str]) -> Optional[int]:
    if not content_range or not content_range.startswith("bytes "):
        return None
    range_part = content_range[6:].split("/", 1)[0]
    if "-" not in range_part:
        return None
    start_str = range_part.split("-", 1)[0].strip()
    return int(start_str) if start_str.isdigit() else None


def download_sqlite_database(
    cfg: SqliteDownloadConfig,
    asset_resolver: Callable[[str, str], tuple[str, str, int, Optional[str]]] = resolve_remote_asset,
    client_factory: Optional[Callable[[], httpx.Client]] = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Download `aoc_tenders.db` or `tenders_vps.db` with range resume, retries, and integrity checks."""
    url, filename, expected_size, expected_sha = asset_resolver(cfg.dataset_id, cfg.target_key)
    cfg.raw_dir.mkdir(parents=True, exist_ok=True)
    dest_path = cfg.raw_dir / filename
    part_path = cfg.raw_dir / f"{filename}.part"
    state_path = cfg.raw_dir / f"{filename}.download.json"

    if dest_path.exists():
        logger.info("Target file %s already exists; verifying integrity...", dest_path)
        size_ok, sha_ok, actual_sha = verify_file_integrity(
            dest_path,
            expected_size=expected_size,
            expected_sha256=expected_sha,
            verify_sha256=cfg.verify_sha256,
            chunk_bytes=cfg.chunk_bytes,
        )
        return asdict(
            DownloadResult(
                target_key=cfg.target_key,
                filename=filename,
                dest_path=str(dest_path),
                status="already_exists",
                bytes_downloaded=expected_size,
                expected_size_bytes=expected_size,
                verified_size=size_ok,
                verified_sha256=sha_ok,
                sha256=actual_sha,
            )
        )

    if not cfg.resume and part_path.exists():
        part_path.unlink()
        state_path.unlink(missing_ok=True)

    existing_bytes = part_path.stat().st_size if part_path.exists() else 0
    if existing_bytes > expected_size:
        logger.warning(
            "Partial file %s (%d bytes) exceeds expected size (%d bytes); resetting.",
            part_path,
            existing_bytes,
            expected_size,
        )
        part_path.unlink()
        existing_bytes = 0

    check_disk_space(cfg.raw_dir, expected_size - existing_bytes, cfg.min_free_bytes_buffer)

    make_client = client_factory or (
        lambda: httpx.Client(follow_redirects=True, timeout=cfg.timeout_seconds)
    )

    attempt = 0
    while existing_bytes < expected_size:
        headers: dict[str, str] = {}
        if existing_bytes > 0:
            headers["Range"] = f"bytes={existing_bytes}-"

        _save_download_state(
            state_path,
            {
                "target_key": cfg.target_key,
                "filename": filename,
                "url": url,
                "expected_size_bytes": expected_size,
                "expected_sha256": expected_sha,
                "bytes_downloaded": existing_bytes,
                "status": "downloading",
            },
        )

        try:
            with make_client() as client:
                with client.stream("GET", url, headers=headers) as response:
                    if response.status_code == 416:
                        if part_path.exists() and part_path.stat().st_size == expected_size:
                            existing_bytes = expected_size
                            break
                        logger.warning("Received HTTP 416 for %s; restarting from byte 0.", filename)
                        part_path.unlink(missing_ok=True)
                        existing_bytes = 0
                        continue

                    if response.status_code in (429, 500, 502, 503, 504):
                        raise httpx.HTTPStatusError(
                            f"Transient HTTP {response.status_code}",
                            request=response.request,
                            response=response,
                        )
                    response.raise_for_status()

                    if existing_bytes > 0 and response.status_code == 206:
                        range_start = _parse_content_range_start(response.headers.get("Content-Range"))
                        if range_start is not None and range_start != existing_bytes:
                            logger.warning(
                                "Range start mismatch (expected %d, got %d); restarting from 0.",
                                existing_bytes,
                                range_start,
                            )
                            part_path.unlink(missing_ok=True)
                            existing_bytes = 0
                            continue
                        mode = "ab"
                    else:
                        if existing_bytes > 0 and response.status_code == 200:
                            logger.info("Host returned 200 OK instead of 206; restarting %s from byte 0.", filename)
                            existing_bytes = 0
                        mode = "wb"

                    last_logged_bytes = existing_bytes
                    with part_path.open(mode) as fh:
                        for chunk in response.iter_bytes(chunk_size=cfg.chunk_bytes):
                            if not chunk:
                                continue
                            fh.write(chunk)
                            existing_bytes += len(chunk)
                            if existing_bytes - last_logged_bytes >= 128 * 1024 * 1024:
                                last_logged_bytes = existing_bytes
                                pct = (existing_bytes / expected_size) * 100.0 if expected_size else 0.0
                                logger.info(
                                    "Progress %s: %.1f%% (%.2f / %.2f GiB)",
                                    filename,
                                    pct,
                                    existing_bytes / (1024**3),
                                    expected_size / (1024**3),
                                )
                                _save_download_state(
                                    state_path,
                                    {
                                        "target_key": cfg.target_key,
                                        "filename": filename,
                                        "url": url,
                                        "expected_size_bytes": expected_size,
                                        "expected_sha256": expected_sha,
                                        "bytes_downloaded": existing_bytes,
                                        "status": "downloading",
                                    },
                                )
                    attempt = 0

        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            attempt += 1
            existing_bytes = part_path.stat().st_size if part_path.exists() else 0
            _save_download_state(
                state_path,
                {
                    "target_key": cfg.target_key,
                    "filename": filename,
                    "url": url,
                    "expected_size_bytes": expected_size,
                    "expected_sha256": expected_sha,
                    "bytes_downloaded": existing_bytes,
                    "status": "interrupted",
                    "last_error": f"{exc.__class__.__name__}: {exc}",
                },
            )
            if attempt > cfg.max_retries:
                raise RuntimeError(
                    f"Download failed for {filename} after {cfg.max_retries} retries at {existing_bytes} bytes."
                ) from exc
            delay = cfg.backoff_seconds * (2 ** (attempt - 1))
            logger.warning(
                "Download interrupted at %d/%d bytes (%s); retrying in %.1fs (%d/%d).",
                existing_bytes,
                expected_size,
                exc,
                delay,
                attempt,
                cfg.max_retries,
            )
            sleep_fn(delay)

    size_ok, sha_ok, actual_sha = verify_file_integrity(
        part_path,
        expected_size=expected_size,
        expected_sha256=expected_sha,
        verify_sha256=cfg.verify_sha256,
        chunk_bytes=cfg.chunk_bytes,
    )
    part_path.replace(dest_path)
    _save_download_state(
        state_path,
        {
            "target_key": cfg.target_key,
            "filename": filename,
            "url": url,
            "expected_size_bytes": expected_size,
            "expected_sha256": expected_sha,
            "bytes_downloaded": expected_size,
            "status": "completed",
            "verified_sha256": sha_ok,
        },
    )
    logger.info("Downloaded and verified %s (%d bytes).", dest_path, expected_size)
    return asdict(
        DownloadResult(
            target_key=cfg.target_key,
            filename=filename,
            dest_path=str(dest_path),
            status="downloaded",
            bytes_downloaded=expected_size,
            expected_size_bytes=expected_size,
            verified_size=size_ok,
            verified_sha256=sha_ok,
            sha256=actual_sha,
        )
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Controlled, resumable downloader for TenderGuard Hugging Face SQLite databases."
    )
    parser.add_argument(
        "--target",
        required=True,
        choices=["aoc", "tenders"],
        help="Which database to download ('aoc' -> aoc_tenders.db, 'tenders' -> tenders_vps.db).",
    )
    parser.add_argument("--no-resume", action="store_true", help="Discard any existing .part file and restart.")
    parser.add_argument("--skip-sha256", action="store_true", help="Verify exact byte size only (skip SHA-256).")
    parser.add_argument("--chunk-mb", type=int, default=8, help="Streaming chunk size in MiB.")
    return parser.parse_args()


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    args = parse_args()
    cfg = SqliteDownloadConfig(
        target_key=args.target,
        resume=not args.no_resume,
        verify_sha256=not args.skip_sha256,
        chunk_bytes=max(1, args.chunk_mb) * 1024 * 1024,
    )
    result = download_sqlite_database(cfg)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
