"""Lesen, Schreiben und Durchsuchen der Datei ~/.ssh/config."""

from __future__ import annotations

import os
import re
from datetime import date
from pathlib import Path

from constants import BOLD, CYAN, DIM, RESET, SSH_CONFIG, SSH_DIR, YELLOW
from models import ConfigBlock
from system_utils import ensure_ssh_dir, fix_permissions


def resolve_identity_path(raw_path: str) -> Path:
    """Löst einen IdentityFile-Pfad aus ~/.ssh/config zuverlässig auf."""
    expanded = os.path.expanduser(raw_path)
    p = Path(expanded)
    if not p.is_absolute():
        if raw_path.startswith(".ssh/") or raw_path.startswith(".ssh\\"):
            p = Path.home() / p
        else:
            p = SSH_DIR / p
    return p.resolve()


def parse_ssh_config() -> list[ConfigBlock]:
    """Parst ~/.ssh/config verlustfrei in Header-, Host- und Match-Blöcke."""
    if not SSH_CONFIG.exists():
        return []

    raw_text = SSH_CONFIG.read_text(encoding="utf-8", errors="replace")
    lines = raw_text.splitlines()
    blocks: list[ConfigBlock] = []
    current = ConfigBlock(kind="header", lines=[])

    for line in lines:
        if re.match(r"^\s*Host\s+", line, re.IGNORECASE):
            if current.lines or current.kind != "header":
                blocks.append(current)
            current = ConfigBlock(kind="host", lines=[line])
        elif re.match(r"^\s*Match\s+", line, re.IGNORECASE):
            if current.lines or current.kind != "header":
                blocks.append(current)
            current = ConfigBlock(kind="match", lines=[line])
        else:
            current.lines.append(line)

    if current.lines or current.kind != "header":
        blocks.append(current)

    return blocks


def write_ssh_config(blocks: list[ConfigBlock]) -> None:
    """Schreibt alle Config-Blöcke sauber zurück in ~/.ssh/config."""
    ensure_ssh_dir()
    out_lines: list[str] = []
    for block in blocks:
        out_lines.extend(block.lines)

    content = "\n".join(out_lines)
    content = re.sub(r"\n{3,}", "\n\n", content).strip("\n")
    if content:
        content += "\n"

    SSH_CONFIG.write_text(content, encoding="utf-8")
    fix_permissions()


def get_host_blocks() -> list[ConfigBlock]:
    """Gibt alle Host-Blöcke aus ~/.ssh/config zurück."""
    return [b for b in parse_ssh_config() if b.kind == "host"]


def get_hosts_for_key(priv_path: Path) -> list[ConfigBlock]:
    """Findet alle Host-Blöcke, die einen bestimmten Private Key referenzieren."""
    target = priv_path.resolve()
    matched: list[ConfigBlock] = []
    for block in get_host_blocks():
        for raw_id in block.get_identity_files():
            if resolve_identity_path(raw_id) == target:
                matched.append(block)
                break
    return matched


def get_configured_identity_files() -> set[Path]:
    """Liest alle bereits in ~/.ssh/config referenzierten IdentityFiles aus."""
    configured: set[Path] = set()
    for block in get_host_blocks():
        for raw_id in block.get_identity_files():
            configured.add(resolve_identity_path(raw_id))
    return configured


def print_manual_hook_tutorial(key_path: Path, reason: str) -> None:
    """Gibt eine kompakte, allgemeine Anleitung zum manuellen Einbinden aus."""
    key_name = key_path.name
    print(f"\n{YELLOW}[HINWEIS]{RESET} Key {BOLD}{key_name}{RESET} wurde nicht eingebunden ({reason}).")
    print(f"{DIM}Manueller Eintrag in {SSH_CONFIG}:{RESET}")
    print(
        f"{CYAN}"
        f"  Host mein-server\n"
        f"      HostName server.example.com\n"
        f"      User benutzer\n"
        f"      IdentityFile ~/.ssh/{key_name}\n"
        f"      IdentitiesOnly yes"
        f"{RESET}"
    )
    print(f"{DIM}Verbindung anschließend testen mit:{RESET} {CYAN}ssh mein-server{RESET}\n")


def append_host_to_config(
    host_alias: str, hostname: str, user: str, key_name: str | None, port: str = "22"
) -> None:
    """Hängt einen sauberen Host-Block an ~/.ssh/config an."""
    ensure_ssh_dir()
    existing = ""
    if SSH_CONFIG.exists():
        existing = SSH_CONFIG.read_text(encoding="utf-8", errors="replace")

    prefix = "\n" if existing and not existing.endswith("\n\n") else ""
    if existing and not existing.endswith("\n"):
        prefix = "\n\n"

    label = key_name if key_name else "manuell"
    lines = [
        f"{prefix}# Hinzugefügt am {date.today().isoformat()} ({label})",
        f"Host {host_alias}",
        f"    HostName {hostname}",
        f"    User {user}",
    ]
    if port and port != "22":
        lines.append(f"    Port {port}")
    if key_name:
        lines.extend([
            f"    IdentityFile ~/.ssh/{key_name}",
            "    IdentitiesOnly yes",
        ])
    lines.append("")

    with SSH_CONFIG.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines))

    if key_name:
        fix_permissions(SSH_DIR / key_name, SSH_DIR / f"{key_name}.pub")
    else:
        fix_permissions()