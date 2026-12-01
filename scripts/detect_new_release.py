#!/usr/bin/env python3

from concurrent.futures import ThreadPoolExecutor
import hashlib
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

SNAPCRAFT_FILE = Path("snap/snapcraft.yaml")
DOWNLOAD_URL = "https://antigravity.google/download"
URL_TEMPLATE = (
    "https://storage.googleapis.com/antigravity-public/antigravity-hub/"
    "{version}-{build}/{arch}/Antigravity.tar.gz"
)
TARBALL_URL_PATTERN = re.compile(
    r"https://storage\.googleapis\.com/antigravity-public/antigravity-hub/"
    r"(\d+\.\d+\.\d+)-(\d+)/(linux-x64|linux-arm)/Antigravity\.tar\.gz"
)


def fail(message: str) -> "None":
    print(f"::error::{message}")
    raise SystemExit(1)


def fetch_latest_release() -> tuple[str, str]:
    request = urllib.request.Request(
        DOWNLOAD_URL,
        headers={"User-Agent": "antigravity-snap-release-monitor/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            html = response.read().decode("utf-8")
    except (urllib.error.URLError, TimeoutError) as exc:
        fail(f"Failed to fetch {DOWNLOAD_URL}: {exc}")

    by_release: dict[tuple[str, str], set[str]] = {}
    for match in TARBALL_URL_PATTERN.finditer(html):
        version, build, arch = match.groups()
        by_release.setdefault((version, build), set()).add(arch)

    best: tuple[tuple[int, int, int, int], str, str] | None = None
    for (version, build), arches in by_release.items():
        if {"linux-x64", "linux-arm"} != arches:
            continue
        key = tuple(map(int, version.split("."))) + (int(build),)
        if best is None or key > best[0]:
            best = (key, version, build)

    if best is None:
        fail("Could not find Antigravity Linux release URLs on download page")
    return best[1], best[2]


def compute_sha256(url: str) -> str:
    digest = hashlib.sha256()
    total_bytes = 0
    try:
        with urllib.request.urlopen(url, timeout=180) as response:
            expected_length = response.headers.get("Content-Length")
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                total_bytes += len(chunk)
                digest.update(chunk)
    except (urllib.error.URLError, TimeoutError) as exc:
        fail(f"Failed to download {url}: {exc}")

    if expected_length is not None and total_bytes != int(expected_length):
        fail(f"Incomplete download for {url}: got {total_bytes} of {expected_length} bytes")
    return digest.hexdigest()


def main() -> int:
    if not SNAPCRAFT_FILE.is_file():
        fail(f"{SNAPCRAFT_FILE} not found")

    original_text = SNAPCRAFT_FILE.read_text()
    expected_match = re.search(
        r"(?m)^version:\s*['\"]?([^'\"\s]+)['\"]?\s*$",
        original_text,
    )
    if expected_match is None:
        fail(f"Could not read version from {SNAPCRAFT_FILE}")
    expected_version = expected_match.group(1)

    detected_version, detected_build = fetch_latest_release()
    detected_linux_x64 = URL_TEMPLATE.format(
        version=detected_version,
        build=detected_build,
        arch="linux-x64",
    )
    detected_linux_arm = URL_TEMPLATE.format(
        version=detected_version,
        build=detected_build,
        arch="linux-arm",
    )

    changed = False
    if detected_version != expected_version:
        with ThreadPoolExecutor(max_workers=2) as executor:
            fut_x64 = executor.submit(compute_sha256, detected_linux_x64)
            fut_arm = executor.submit(compute_sha256, detected_linux_arm)
            x64_sha256 = fut_x64.result()
            arm_sha256 = fut_arm.result()

        updated_text, c1 = re.subn(
            r"(?m)^version:\s*['\"][^'\"]+['\"]\s*$",
            f"version: '{detected_version}'",
            original_text,
            count=1,
        )
        updated_text, c2 = re.subn(
            r"(?m)^(\s*)URL=https://.*/linux-x64/Antigravity\.tar\.gz\n\1SHA256=[0-9a-f]{64}$",
            rf"\1URL={detected_linux_x64}\n\1SHA256={x64_sha256}",
            updated_text,
            count=1,
        )
        updated_text, c3 = re.subn(
            r"(?m)^(\s*)URL=https://.*/linux-arm/Antigravity\.tar\.gz\n\1SHA256=[0-9a-f]{64}$",
            rf"\1URL={detected_linux_arm}\n\1SHA256={arm_sha256}",
            updated_text,
            count=1,
        )
        if (c1, c2, c3) != (1, 1, 1):
            fail(f"Failed to patch {SNAPCRAFT_FILE} fields")
        if updated_text != original_text:
            SNAPCRAFT_FILE.write_text(updated_text)
            changed = True

    print(f"detected_version={detected_version}")
    print(f"detected_build={detected_build}")
    print(f"changed={'true' if changed else 'false'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
