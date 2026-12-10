"""Globale Konstanten, ANSI-Sequenzen und Standardpfade."""

from pathlib import Path

# ANSI-Farben & Steuerung
RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
CYAN = "\033[36m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
HIDE_CURSOR = "\033[?25l"
SHOW_CURSOR = "\033[?25h"

SSH_DIR = Path.home() / ".ssh"
SSH_CONFIG = SSH_DIR / "config"

IGNORED_SSH_FILES = {
    "config",
    "known_hosts",
    "known_hosts.old",
    "authorized_keys",
    "authorized_keys2",
    "environment",
    "rc",
}