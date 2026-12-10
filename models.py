"""Datenmodelle für SSH-Keys und Konfigurationsblöcke."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from constants import SSH_DIR


@dataclass
class KeyEntry:
    """Repräsentiert einen SSH-Key im Verzeichnis ~/.ssh."""

    name: str
    priv_path: Path | None
    pub_path: Path | None

    @property
    def has_pair(self) -> bool:
        return bool(
            self.priv_path
            and self.priv_path.exists()
            and self.pub_path
            and self.pub_path.exists()
        )

    @property
    def primary_path(self) -> Path:
        if self.priv_path and self.priv_path.exists():
            return self.priv_path
        if self.pub_path and self.pub_path.exists():
            return self.pub_path
        return SSH_DIR / self.name


@dataclass
class ConfigBlock:
    """Repräsentiert einen Abschnitt in ~/.ssh/config."""

    kind: str  # "header", "host", "match"
    lines: list[str] = field(default_factory=list)

    @property
    def host_pattern(self) -> str:
        if self.kind != "host" or not self.lines:
            return ""
        match = re.match(r"^\s*Host\s+(.+)$", self.lines[0], re.IGNORECASE)
        return match.group(1).strip() if match else ""

    def get_directive(self, key: str) -> str:
        pattern = re.compile(rf"^\s*{re.escape(key)}\s+(.+)$", re.IGNORECASE)
        for line in self.lines[1:]:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            m = pattern.match(line)
            if m:
                return m.group(1).strip().strip('"').strip("'")
        return ""

    def get_identity_files(self) -> list[str]:
        result: list[str] = []
        pattern = re.compile(r"^\s*IdentityFile\s+(.+)$", re.IGNORECASE)
        for line in self.lines[1:]:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            m = pattern.match(line)
            if m:
                result.append(m.group(1).strip().strip('"').strip("'"))
        return result

    def set_host_pattern(self, new_host: str) -> None:
        if self.kind == "host" and self.lines:
            self.lines[0] = f"Host {new_host}"

    def set_directive(self, key: str, value: str | None) -> None:
        """Setzt, aktualisiert oder entfernt eine Direktive innerhalb eines Host-Blocks."""
        if self.kind != "host":
            return

        pattern = re.compile(rf"^(\s*){re.escape(key)}\s+.+$", re.IGNORECASE)
        new_lines: list[str] = [self.lines[0]]
        found = False
        indent = "    "

        for line in self.lines[1:]:
            m = pattern.match(line)
            if m:
                indent = m.group(1) or "    "
                if value is not None and not found:
                    new_lines.append(f"{indent}{key} {value}")
                    found = True
            else:
                new_lines.append(line)

        if value is not None and not found:
            insert_idx = len(new_lines)
            while insert_idx > 1 and new_lines[insert_idx - 1].strip() == "":
                insert_idx -= 1
            new_lines.insert(insert_idx, f"{indent}{key} {value}")

        self.lines = new_lines