"""Betriebssystem-Helfer: Dateirechte, Verzeichnis-Setup, Zwischenablage und Git-E-Mail."""

from __future__ import annotations

import getpass
import os
import shutil
import stat
import subprocess
from pathlib import Path

from constants import RESET, SSH_CONFIG, SSH_DIR, YELLOW


def ensure_ssh_dir() -> None:
    """Erstellt ~/.ssh mit sicheren Rechten falls nicht vorhanden."""
    SSH_DIR.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        os.chmod(SSH_DIR, 0o700)


def fix_permissions(priv_key: Path | None = None, pub_key: Path | None = None) -> None:
    """Setzt unter Linux/WSL/macOS die von OpenSSH geforderten Dateirechte."""
    if os.name == "nt":
        return
    try:
        if SSH_DIR.exists():
            os.chmod(SSH_DIR, 0o700)
        if priv_key and priv_key.exists():
            os.chmod(priv_key, 0o600)
        if pub_key and pub_key.exists():
            os.chmod(pub_key, 0o644)
        if SSH_CONFIG.exists():
            os.chmod(SSH_CONFIG, 0o600)
    except OSError as exc:
        print(f"{YELLOW}[WARNUNG]{RESET} Dateirechte konnten nicht gesetzt werden: {exc}")


def get_default_email() -> str:
    """Ermittelt eine sinnvolle Standard-Adresse für den Key-Kommentar."""
    try:
        res = subprocess.run(
            ["git", "config", "--get", "user.email"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except Exception:
        pass
    return f"{getpass.getuser()}@local"


def copy_to_clipboard(text: str) -> bool:
    """Kopiert Text plattformübergreifend in die Zwischenablage."""
    commands = []
    if os.name == "nt" or shutil.which("clip.exe"):
        commands.append(["clip.exe"])
    if shutil.which("pbcopy"):
        commands.append(["pbcopy"])
    if shutil.which("wl-copy"):
        commands.append(["wl-copy"])
    if shutil.which("xclip"):
        commands.append(["xclip", "-selection", "clipboard"])
    if shutil.which("xsel"):
        commands.append(["xsel", "--clipboard", "--input"])

    for cmd in commands:
        try:
            subprocess.run(
                cmd,
                input=text,
                text=True,
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
        except Exception:
            continue
    return False


def get_permissions_label(path: Path | None) -> str:
    """Gibt Dateirechte lesbar zurück."""
    if not path or not path.exists():
        return "nicht vorhanden"
    if os.name == "nt":
        return "Windows-ACL"
    st = path.stat()
    return f"{stat.filemode(st.st_mode)} ({oct(st.st_mode & 0o777)[2:]})"