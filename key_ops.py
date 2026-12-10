"""Erkennung und Metadaten-Auslese von SSH-Schlüsseldateien."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from constants import IGNORED_SSH_FILES, SSH_DIR
from models import KeyEntry


def is_private_key_file(path: Path) -> bool:
    """Prüft anhand des Headers, ob eine Datei ein SSH Private Key ist."""
    if not path.is_file():
        return False
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as f:
            first_line = f.readline(128).strip()
        return first_line.startswith("-----BEGIN ") and "PRIVATE KEY-----" in first_line
    except OSError:
        return False


def discover_ssh_keys() -> list[KeyEntry]:
    """Findet alle SSH-Keys (Paare, einzelne Private Keys und verwaiste .pub-Dateien) in ~/.ssh."""
    if not SSH_DIR.exists():
        return []

    seen_names: set[str] = set()
    entries: list[KeyEntry] = []

    for pub_file in sorted(SSH_DIR.glob("*.pub")):
        base_name = pub_file.stem
        priv_file = SSH_DIR / base_name
        seen_names.add(base_name)
        entries.append(
            KeyEntry(
                name=base_name,
                priv_path=priv_file if priv_file.exists() else None,
                pub_path=pub_file,
            )
        )

    for item in sorted(SSH_DIR.iterdir()):
        if item.name in seen_names or item.name in IGNORED_SSH_FILES:
            continue
        if item.suffix in (".pub", ".bak", ".old"):
            continue
        if is_private_key_file(item):
            seen_names.add(item.name)
            entries.append(
                KeyEntry(
                    name=item.name,
                    priv_path=item,
                    pub_path=None,
                )
            )

    return entries


def get_key_fingerprint_info(key_path: Path) -> dict[str, str]:
    """Liest Bitlänge, SHA256-Fingerprint, Kommentar und Algorithmus per ssh-keygen aus."""
    info = {
        "bits": "unbekannt",
        "fingerprint": "nicht ermittelbar",
        "comment": "-",
        "algo": "unbekannt",
    }
    try:
        res = subprocess.run(
            ["ssh-keygen", "-l", "-f", str(key_path)],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode == 0 and res.stdout.strip():
            line = res.stdout.strip().splitlines()[0]
            m = re.match(r"^(\d+)\s+(\S+)\s+(.*?)\s+\(([^)]+)\)$", line)
            if m:
                info["bits"] = m.group(1)
                info["fingerprint"] = m.group(2)
                info["comment"] = m.group(3)
                info["algo"] = m.group(4)
            else:
                info["fingerprint"] = line
    except Exception:
        pass
    return info