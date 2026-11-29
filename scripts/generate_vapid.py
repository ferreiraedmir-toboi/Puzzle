"""Gera um par de chaves VAPID (pública e privada) para configurar Web Push no GitHub Secrets.

Uso:
  pip install py-vapid
  python3 scripts/generate_vapid.py
"""

from __future__ import annotations

import base64
import sys


def main() -> int:
    try:
        from cryptography.hazmat.primitives import serialization
        from py_vapid import Vapid
    except ImportError:
        print("Instale primeiro: pip install -r generator/requirements.txt", file=sys.stderr)
        return 1

    vapid = Vapid()
    vapid.generate_keys()

    pub_bytes = vapid.public_key.public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    priv_bytes = vapid.private_key.private_numbers().private_value.to_bytes(32, "big")

    pub_b64 = base64.urlsafe_b64encode(pub_bytes).rstrip(b"=").decode("ascii")
    priv_b64 = base64.urlsafe_b64encode(priv_bytes).rstrip(b"=").decode("ascii")

    print("Adicione aos GitHub Secrets do seu repositório:\n")
    print(f"VAPID_PUBLIC_KEY={pub_b64}")
    print(f"VAPID_PRIVATE_KEY={priv_b64}")
    print("VAPID_SUBJECT=mailto:seu-email@exemplo.com")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
