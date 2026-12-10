#!/usr/bin/env python3
"""Minimalistischer, plattformübergreifender SSH-Key & Config Manager (Linux/WSL, macOS & Windows)."""

from __future__ import annotations

import sys

from constants import BOLD, CYAN, DIM, RESET
from host_workflows import manage_ssh_config_menu
from key_workflows import (
    create_new_key,
    manage_existing_keys_menu,
    scan_existing_keys,
)
from ui import enable_ansi_windows, select_option


def main() -> None:
    enable_ansi_windows()
    print(f"{BOLD}{CYAN}=== SSH Key & Config Manager ==={RESET}")
    try:
        scan_existing_keys()
        while True:
            print()
            mode = select_option(
                "Hauptmenü – Was möchtest du tun?",
                [
                    ("Vorhandene Keys verwalten", "Keys anzeigen, kopieren, umbenennen, Hosts zuweisen oder löschen"),
                    ("Neuen SSH-Key anlegen", "Benannten Key erstellen & optional in ~/.ssh/config eintragen"),
                    ("SSH-Config Hosts verwalten", "HostName, Alias, User oder Port in ~/.ssh/config ändern"),
                    ("Beenden", "Programm verlassen"),
                ],
            )
            if mode == 0:
                manage_existing_keys_menu()
            elif mode == 1:
                create_new_key()
            elif mode == 2:
                manage_ssh_config_menu()
            else:
                print(f"{DIM}Beendet.{RESET}")
                break
    except KeyboardInterrupt:
        print(f"\n{DIM}Abgebrochen.{RESET}")
        sys.exit(0)


if __name__ == "__main__":
    main()