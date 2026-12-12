"""Fetch the two SFR-M v1 files used in the local project."""
import hashlib
import json
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen

from dataset import SHA256, SOURCE

FILES = [
    (SOURCE, "5cb3ed3d-62c1-497d-a9a9-6dd620662ad4", SHA256),
    (SOURCE.with_name(SOURCE.name.replace("embeddings", "flow-tokens")),
     "4218717f-53b7-4a1a-98c5-930fd95896a7",
     "e3d7594a0e3ec66d40414c66379535ffe2008b16225f3f9224a14d7a9016a13b"),
]


def verify(path, expected):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch for {path}")


def fetch(path, file_id, expected):
    if path.exists():
        verify(path, expected)
        print(f"Verified {path.name}")
        return
    path.parent.mkdir(exist_ok=True)
    request = Request(
        f"https://data.mendeley.com/public-api/datasets/wc48j3hn7w/files/{file_id}/file_downloaded",
        headers={"User-Agent": "VPN-Session-Review/1.0", "Accept": "application/json"},
    )
    with urlopen(request, timeout=30) as response:
        url = json.load(response)["url"]
    if not url.startswith("https://"):
        raise ValueError("Expected an HTTPS download URL")
    print(f"Downloading {path.name}", flush=True)
    with NamedTemporaryFile(dir=path.parent, suffix=".part", delete=False) as output:
        tmp = Path(output.name)
    try:
        with urlopen(url, timeout=120) as response, tmp.open("wb") as stream:
            while block := response.read(1024 * 1024):
                stream.write(block)
        verify(tmp, expected)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
    print(f"Verified {path.name}")


if __name__ == "__main__":
    try:
        for name, file_id, checksum in FILES:
            fetch(Path(__file__).resolve().parent / name, file_id, checksum)
    except (OSError, ValueError, KeyError) as error:
        sys.exit(f"Dataset setup failed: {error}. See README.md for manual setup.")
