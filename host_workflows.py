"""Interaktive Workflows zur Verwaltung von Host-Blöcken in ~/.ssh/config."""

from __future__ import annotations

import getpass
from pathlib import Path

from constants import BOLD, CYAN, GREEN, RESET, SSH_CONFIG, SSH_DIR, YELLOW
from key_ops import discover_ssh_keys
from ssh_config import append_host_to_config, parse_ssh_config, write_ssh_config
from ui import prompt_text, select_option


def interactive_host_setup(key_name: str | None) -> tuple[str, str]:
    """Fragt HostName, optionalen Alias, User und Port ab und speichert den Block in ~/.ssh/config."""
    hostname = prompt_text(
        "Ziel-Server (HostName, z. B. server.example.com oder 192.168.1.10)",
        validator=lambda v: "Keine Leerzeichen erlaubt." if " " in v else None,
    )

    use_alias = select_option(
        "Möchtest du einen eigenen Host-Alias für ~/.ssh/config vergeben?",
        [
            ("Nein", f"Nutzt '{hostname}' direkt als Host-Eintrag"),
            ("Ja", "Praktisch für kurze Namen oder mehrere Zugänge auf demselben Server"),
        ],
        horizontal=True,
    )

    if use_alias == 1:
        default_alias = key_name.replace("_", "-") if key_name else hostname.split(".")[0]
        host_alias = prompt_text(
            "Gewünschter Host-Alias",
            default=default_alias,
            validator=lambda v: "Keine Leerzeichen erlaubt." if " " in v else None,
        )
    else:
        host_alias = hostname

    user = prompt_text("SSH-Benutzername", default=getpass.getuser())
    port = prompt_text(
        "SSH-Port",
        default="22",
        validator=lambda v: "Bitte gültige Portnummer (1-65535) eingeben."
        if (not v.isdigit() or not (1 <= int(v) <= 65535))
        else None,
    )

    append_host_to_config(
        host_alias=host_alias, hostname=hostname, user=user, key_name=key_name, port=port
    )
    print(f"{GREEN}✔ Eintrag für '{host_alias}' in {SSH_CONFIG} gespeichert.{RESET}")
    return host_alias, user


def edit_single_host_block(block_index: int) -> None:
    """Interaktives Bearbeitungsmenü für einen konkreten Host-Block aus ~/.ssh/config."""
    while True:
        blocks = parse_ssh_config()
        if block_index < 0 or block_index >= len(blocks) or blocks[block_index].kind != "host":
            return

        block = blocks[block_index]
        cur_alias = block.host_pattern
        cur_hostname = block.get_directive("HostName") or "(nicht gesetzt)"
        cur_user = block.get_directive("User") or "(Standard)"
        cur_port = block.get_directive("Port") or "22"
        cur_ids = ", ".join(block.get_identity_files()) or "(keiner)"

        print(f"\n{BOLD}{CYAN}=== Host-Eintrag bearbeiten: {cur_alias} ==={RESET}")
        print(f"  {BOLD}Host (Alias):{RESET}   {cur_alias}")
        print(f"  {BOLD}HostName:{RESET}       {cur_hostname}")
        print(f"  {BOLD}User:{RESET}           {cur_user}")
        print(f"  {BOLD}Port:{RESET}           {cur_port}")
        print(f"  {BOLD}IdentityFile:{RESET}   {cur_ids}\n")

        choice = select_option(
            "Was möchtest du an diesem Host-Eintrag ändern?",
            [
                ("HostName ändern", f"Aktuell: {cur_hostname}"),
                ("Host-Alias ändern", f"Aktuell: {cur_alias}"),
                ("SSH-Benutzername (User) ändern", f"Aktuell: {cur_user}"),
                ("SSH-Port ändern", f"Aktuell: {cur_port}"),
                ("Zugewiesenen Key (IdentityFile) ändern", f"Aktuell: {cur_ids}"),
                ("Host-Eintrag aus ~/.ssh/config löschen", "Entfernt diesen Host-Block"),
                ("Zurück", "Zurück zur vorherigen Ansicht"),
            ],
        )

        if choice == 0:
            default_hn = "" if cur_hostname == "(nicht gesetzt)" else cur_hostname
            new_hn = prompt_text(
                "Neuer HostName (Domain oder IP-Adresse)",
                default=default_hn,
                validator=lambda v: "Keine Leerzeichen erlaubt." if " " in v else None,
            )
            block.set_directive("HostName", new_hn)
            write_ssh_config(blocks)
            print(f"{GREEN}✔ HostName auf '{new_hn}' geändert.{RESET}")

        elif choice == 1:
            new_alias = prompt_text(
                "Neuer Host-Alias",
                default=cur_alias,
                validator=lambda v: "Keine Leerzeichen erlaubt." if " " in v else None,
            )
            block.set_host_pattern(new_alias)
            write_ssh_config(blocks)
            print(f"{GREEN}✔ Host-Alias auf '{new_alias}' geändert.{RESET}")

        elif choice == 2:
            default_u = "" if cur_user == "(Standard)" else cur_user
            new_user = prompt_text(
                "Neuer SSH-Benutzername (leer lassen zum Entfernen)",
                default=default_u,
                required=False,
                validator=lambda v: "Keine Leerzeichen erlaubt." if " " in v else None,
            )
            block.set_directive("User", new_user if new_user else None)
            write_ssh_config(blocks)
            print(f"{GREEN}✔ User aktualisiert.{RESET}")

        elif choice == 3:
            new_port = prompt_text(
                "Neuer SSH-Port",
                default=cur_port,
                validator=lambda v: "Bitte gültige Portnummer (1-65535) eingeben."
                if (not v.isdigit() or not (1 <= int(v) <= 65535))
                else None,
            )
            block.set_directive("Port", None if new_port == "22" else new_port)
            write_ssh_config(blocks)
            print(f"{GREEN}✔ Port auf '{new_port}' gesetzt.{RESET}")

        elif choice == 4:
            keys = [k for k in discover_ssh_keys() if k.priv_path and k.priv_path.exists()]
            if not keys:
                print(f"{YELLOW}Keine Private Keys in {SSH_DIR} gefunden.{RESET}")
                continue
            key_opts = [(k.name, str(k.priv_path)) for k in keys] + [
                ("IdentityFile entfernen", "Keinen spezifischen Key erzwingen")
            ]
            k_idx = select_option("Welcher Key soll für diesen Host verwendet werden?", key_opts)
            if k_idx < len(keys):
                chosen_key = keys[k_idx].name
                block.set_directive("IdentityFile", f"~/.ssh/{chosen_key}")
                block.set_directive("IdentitiesOnly", "yes")
                write_ssh_config(blocks)
                print(f"{GREEN}✔ IdentityFile auf '~/.ssh/{chosen_key}' gesetzt.{RESET}")
            else:
                block.set_directive("IdentityFile", None)
                block.set_directive("IdentitiesOnly", None)
                write_ssh_config(blocks)
                print(f"{GREEN}✔ IdentityFile aus Host-Block entfernt.{RESET}")

        elif choice == 5:
            confirm = select_option(
                f"Host-Eintrag '{cur_alias}' wirklich aus {SSH_CONFIG} löschen?",
                [
                    ("Nein, behalten", "Nichts ändern"),
                    ("Ja, Eintrag löschen", "Host-Block dauerhaft aus ~/.ssh/config entfernen"),
                ],
                horizontal=True,
            )
            if confirm == 1:
                del blocks[block_index]
                write_ssh_config(blocks)
                print(f"{GREEN}✔ Host-Eintrag '{cur_alias}' wurde gelöscht.{RESET}")
                return

        else:
            return


def manage_ssh_config_menu() -> None:
    """Listet alle Host-Blöcke aus ~/.ssh/config auf und erlaubt deren Bearbeitung."""
    while True:
        blocks = parse_ssh_config()
        host_indices = [i for i, b in enumerate(blocks) if b.kind == "host"]

        options: list[tuple[str, str]] = []
        for idx in host_indices:
            b = blocks[idx]
            hname = b.get_directive("HostName") or "-"
            huser = b.get_directive("User") or "-"
            ids = ", ".join(Path(x).name for x in b.get_identity_files()) or "-"
            options.append((f"Host {b.host_pattern}", f"HostName: {hname} | User: {huser} | Key: {ids}"))

        options.append(("+ Neuen Host-Eintrag anlegen", "Neuen Server-Block in ~/.ssh/config hinzufügen"))
        options.append(("Zurück zum Hauptmenü", ""))

        print()
        choice = select_option(f"Eintrag in {SSH_CONFIG} verwalten:", options)
        if choice < len(host_indices):
            edit_single_host_block(host_indices[choice])
        elif choice == len(host_indices):
            keys = [k for k in discover_ssh_keys() if k.priv_path and k.priv_path.exists()]
            selected_key: str | None = None
            if keys:
                k_opts = [(k.name, "Diesen Key zuweisen") for k in keys] + [
                    ("Keinen bestimmten Key festlegen", "Nur HostName / User / Port eintragen")
                ]
                k_choice = select_option("Welcher Key soll für den neuen Host verwendet werden?", k_opts)
                if k_choice < len(keys):
                    selected_key = keys[k_choice].name
            interactive_host_setup(selected_key)
        else:
            return