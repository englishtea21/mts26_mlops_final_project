import hashlib
from pathlib import Path

SOURCE = Path("datasets/SFR-M_embeddings_iscx-vpn-nonvpn_nB-64_b-2_M-4.parquet")
SHA256 = "4bb5b0fa8327d18927c2cde79cc621fa5a4a9754e73d938aefaaccd1a3f5c3c4"


def source():
    if not SOURCE.is_file():
        raise FileNotFoundError(f"Missing local dataset: {SOURCE}")
    with SOURCE.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SHA256:
            raise ValueError(f"Unexpected dataset checksum for {SOURCE}")
    return SOURCE
