"""Generate VAPID P-256 keys for Web Push notifications and optionally write them into .env."""

from __future__ import annotations

import argparse
import base64
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def generate_vapid_pair() -> tuple[str, str]:
    """Generate (public_key_b64url, private_key_b64url) using ECDSA P-256."""
    private_key = ec.generate_private_key(ec.SECP256R1())
    priv_num = private_key.private_numbers().private_value
    priv_bytes = priv_num.to_bytes(32, "big")
    pub_bytes = private_key.public_key().public_bytes(
        Encoding.X962, PublicFormat.UncompressedPoint
    )
    return _b64url(pub_bytes), _b64url(priv_bytes)


def upsert_env_file(env_path: Path, values: dict[str, str]) -> None:
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    remaining = dict(values)
    updated_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if "=" in stripped and not stripped.startswith("#"):
            key = stripped.split("=", 1)[0].strip()
            if key in remaining:
                updated_lines.append(f"{key}={remaining.pop(key)}")
                continue
        updated_lines.append(line)
    for k, v in remaining.items():
        updated_lines.append(f"{k}={v}")
    env_path.write_text("\n".join(updated_lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Sensei Web Push VAPID keypair.")
    parser.add_argument("--write-env", action="store_true", help="Write generated keys directly into .env")
    parser.add_argument("--subject", default="mailto:sensei@localhost", help="VAPID contact URI")
    args = parser.parse_args()

    pub, priv = generate_vapid_pair()
    if args.write_env:
        env_path = Path(__file__).resolve().parent.parent / ".env"
        upsert_env_file(
            env_path,
            {
                "VAPID_PUBLIC_KEY": pub,
                "VAPID_PRIVATE_KEY": priv,
                "VAPID_SUBJECT": args.subject,
            },
        )
        print(f"Wrote VAPID keys to {env_path}")
    print(f"VAPID_PUBLIC_KEY={pub}")
    print(f"VAPID_PRIVATE_KEY={priv}")
    print(f"VAPID_SUBJECT={args.subject}")


if __name__ == "__main__":
    main()
