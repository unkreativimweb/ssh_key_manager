"""Interaktive Workflows zum Scannen, Anzeigen, Erstellen, Umbenennen und Löschen von SSH-Keys."""

from __future__ import annotations

import getpass
import re
import subprocess
from pathlib import Path

from constants import BOLD, CYAN, DIM, GREEN, RED, RESET, SSH_CONFIG, SSH_DIR, YELLOW
from host_workflows import edit_single_host_block, interactive_host_setup
from key_ops import discover_ssh_keys, get_key_fingerprint_info
from models import ConfigBlock, KeyEntry
from ssh_config import (
    get_configured_identity_files,
    get_hosts_for_key,
    parse_ssh_config,
    print_manual_hook_tutorial,
    resolve_identity_path,
    write_ssh_config,
)
from system_utils import (
    copy_to_clipboard,
    ensure_ssh_dir,
    fix_permissions,
    get_default_email,
    get_permissions_label,
)
from ui import prompt_text, select_option


def scan_existing_keys() -> None:
    """Prüft beim Start auf vorhandene, noch nicht in ~/.ssh/config hinterlegte Keys."""
    if not SSH_DIR.exists():
        return

    configured = get_configured_identity_files()
    unconfigured_pairs: list[Path] = []
    broken_keys: list[Path] = []

    for pub_file in sorted(SSH_DIR.glob("*.pub")):
        priv_file = pub_file.with_suffix("")
        if not priv_file.exists():
            broken_keys.append(pub_file)
            continue
        if priv_file.resolve() not in configured:
            unconfigured_pairs.append(priv_file)

    for orphan in broken_keys:
        print(
            f"\n{YELLOW}[WARNUNG]{RESET} Verwaiste Public-Key-Datei ohne Private Key gefunden: "
            f"{BOLD}{orphan.name}{RESET}"
        )

    if not unconfigured_pairs:
        return

    print(f"\n{YELLOW}Gefundene SSH-Keys ohne Eintrag in {SSH_CONFIG}:{RESET}")
    for key in unconfigured_pairs:
        print(f"  • {BOLD}{key.name}{RESET}")

    for key in unconfigured_pairs:
        print()
        choice = select_option(
            f"Vorhandenen Key '{key.name}' jetzt in ~/.ssh/config einhängen?",
            [
                ("Ja, jetzt einhängen", "HostName & optionalen Alias für diesen Key festlegen"),
                ("Überspringen", "Key vorerst unverändert lassen"),
            ],
            horizontal=True,
        )
        if choice == 0:
            try:
                fix_permissions(key, key.with_suffix(".pub"))
                host_alias, user = interactive_host_setup(key.name)
                print(f"{DIM}Test-Befehl: ssh {user}@{host_alias}{RESET}")
            except Exception as exc:
                print_manual_hook_tutorial(key, f"Fehler beim Einbinden: {exc}")


def show_key_details(entry: KeyEntry) -> None:
    """Zeigt vollständige Details, Fingerprint, Hosts und Public Key eines Keys an."""
    info = get_key_fingerprint_info(entry.primary_path)
    linked_hosts = get_hosts_for_key(entry.priv_path) if entry.priv_path else []

    print(f"\n{BOLD}{CYAN}=== Key-Details: {entry.name} ==={RESET}")
    print(f"  {BOLD}Algorithmus:{RESET}  {info['algo']} ({info['bits']} Bit)")
    print(f"  {BOLD}Fingerprint:{RESET}  {info['fingerprint']}")
    print(f"  {BOLD}Kommentar:{RESET}    {info['comment']}")
    print(
        f"  {BOLD}Private Key:{RESET}  "
        f"{entry.priv_path if entry.priv_path and entry.priv_path.exists() else f'{RED}fehlt{RESET}'} "
        f"{DIM}[{get_permissions_label(entry.priv_path)}]{RESET}"
    )
    print(
        f"  {BOLD}Public Key:{RESET}   "
        f"{entry.pub_path if entry.pub_path and entry.pub_path.exists() else f'{YELLOW}fehlt{RESET}'} "
        f"{DIM}[{get_permissions_label(entry.pub_path)}]{RESET}"
    )

    if linked_hosts:
        print(f"  {BOLD}Verknüpfte Hosts ({SSH_CONFIG}):{RESET}")
        for hb in linked_hosts:
            hname = hb.get_directive("HostName") or hb.host_pattern
            huser = hb.get_directive("User") or "-"
            hport = hb.get_directive("Port") or "22"
            print(f"    • {CYAN}{hb.host_pattern}{RESET} → {huser}@{hname}:{hport}")
    else:
        print(f"  {BOLD}Verknüpfte Hosts:{RESET} {DIM}keine Einträge in {SSH_CONFIG}{RESET}")

    pub_content = ""
    if entry.pub_path and entry.pub_path.exists():
        pub_content = entry.pub_path.read_text(encoding="utf-8", errors="replace").strip()
        print(f"\n{BOLD}Public Key Inhalt:{RESET}")
        print(f"{CYAN}{pub_content}{RESET}\n")
    else:
        print()

    actions: list[tuple[str, str]] = []
    if pub_content:
        actions.append(("Public Key in Zwischenablage kopieren", "Kopiert die komplette .pub-Zeile"))
    elif entry.priv_path and entry.priv_path.exists():
        actions.append(
            ("Public Key (.pub) aus Private Key regenerieren", "Erstellt die fehlende .pub-Datei neu")
        )
    actions.append(("Zurück", "Zurück zum Key-Menü"))

    choice = select_option("Aktion wählen:", actions)
    if pub_content and choice == 0:
        if copy_to_clipboard(pub_content):
            print(f"{GREEN}✔ Public Key in die Zwischenablage kopiert.{RESET}\n")
        else:
            print(
                f"{YELLOW}Zwischenablage nicht verfügbar – bitte Public Key oben manuell markieren.{RESET}\n"
            )
    elif not pub_content and entry.priv_path and entry.priv_path.exists() and choice == 0:
        try:
            res = subprocess.run(
                ["ssh-keygen", "-y", "-f", str(entry.priv_path)],
                capture_output=True,
                text=True,
                check=True,
            )
            generated_pub = res.stdout.strip()
            new_pub_path = SSH_DIR / f"{entry.name}.pub"
            new_pub_path.write_text(generated_pub + "\n", encoding="utf-8")
            fix_permissions(entry.priv_path, new_pub_path)
            entry.pub_path = new_pub_path
            print(f"{GREEN}✔ Public Key wiederhergestellt: {new_pub_path}{RESET}")
            print(f"{CYAN}{generated_pub}{RESET}\n")
        except Exception as exc:
            print(f"{RED}Fehler beim Regenerieren des Public Keys: {exc}{RESET}\n")


def rename_ssh_key(entry: KeyEntry) -> KeyEntry:
    """Benennt einen SSH-Key um und aktualisiert Verweise in ~/.ssh/config."""

    def validate_new_name(name: str) -> str | None:
        if name == entry.name:
            return "Der neue Name muss sich vom aktuellen Namen unterscheiden."
        if not re.match(r"^[a-zA-Z0-9._-]+$", name):
            return "Nur Buchstaben, Zahlen, '-', '_' und '.' erlaubt."
        if (SSH_DIR / name).exists() or (SSH_DIR / f"{name}.pub").exists():
            return f"Ein Key mit dem Namen '{name}' existiert bereits!"
        return None

    new_name = prompt_text(f"Neuer Dateiname für '{entry.name}'", validator=validate_new_name)

    new_priv: Path | None = None
    new_pub: Path | None = None

    if entry.priv_path and entry.priv_path.exists():
        new_priv = SSH_DIR / new_name
        entry.priv_path.rename(new_priv)

    if entry.pub_path and entry.pub_path.exists():
        new_pub = SSH_DIR / f"{new_name}.pub"
        entry.pub_path.rename(new_pub)

    fix_permissions(new_priv, new_pub)

    if new_priv and SSH_CONFIG.exists():
        blocks = parse_ssh_config()
        updated_hosts = 0
        old_resolved = (SSH_DIR / entry.name).resolve()
        for block in blocks:
            if block.kind != "host":
                continue
            for raw_id in block.get_identity_files():
                if resolve_identity_path(raw_id) == old_resolved:
                    block.set_directive("IdentityFile", f"~/.ssh/{new_name}")
                    updated_hosts += 1
                    break
        if updated_hosts:
            write_ssh_config(blocks)
            print(f"{GREEN}✔ {updated_hosts} Host-Eintrag/Einträge in {SSH_CONFIG} aktualisiert.{RESET}")

    print(f"{GREEN}✔ Key erfolgreich umbenannt in '{new_name}'.{RESET}\n")
    return KeyEntry(name=new_name, priv_path=new_priv, pub_path=new_pub)


def delete_ssh_key_triple_confirm(entry: KeyEntry) -> bool:
    """Löscht einen SSH-Key erst nach einer dreifachen 'GANZSICHER?'-Sicherheitsabfrage."""
    linked_hosts = get_hosts_for_key(entry.priv_path) if entry.priv_path else []

    print(f"\n{RED}{BOLD}!!! ACHTUNG: SSH-KEY LÖSCHEN !!!{RESET}")
    print(f"  Key-Name:    {BOLD}{entry.name}{RESET}")
    if entry.priv_path and entry.priv_path.exists():
        print(f"  Private Key: {entry.priv_path}")
    if entry.pub_path and entry.pub_path.exists():
        print(f"  Public Key:  {entry.pub_path}")
    if linked_hosts:
        aliases = ", ".join(h.host_pattern for h in linked_hosts)
        print(f"  Verknüpfte Hosts in {SSH_CONFIG}: {YELLOW}{aliases}{RESET}")
    print()

    step1 = select_option(
        f"sicher? (1/3) – Möchtest du den Key '{entry.name}' wirklich löschen?",
        [
            ("Nein, abbrechen", "Sicherer Abbruch – nichts wird gelöscht"),
            ("Ja, weiter zur 2. Bestätigung", "Löschvorgang fortsetzen"),
        ],
        horizontal=True,
    )
    if step1 != 1:
        print(f"{DIM}Löschvorgang abgebrochen. Es wurde nichts verändert.{RESET}\n")
        return False

    print(f"\n{YELLOW}{BOLD}GANZ SICHER? (2/3){RESET} Ein gelöschter Private Key kann nicht wiederhergestellt werden!")
    step2 = input(f"{BOLD}{RED}?{RESET} Tippe exakt {BOLD}JA{RESET} ein, um fortzufahren: ").strip()
    if step2 != "JA":
        print(f"{DIM}Löschvorgang abgebrochen (nicht mit 'JA' bestätigt). Es wurde nichts verändert.{RESET}\n")
        return False

    print(f"\n{RED}{BOLD}DER SCHEIß WIRD GLEICH GELÖSCHT! (3/3) – LETZTE WARNUNG!{RESET}")
    step3 = input(
        f"{BOLD}{RED}?{RESET} Gib den exakten Dateinamen {BOLD}{entry.name}{RESET} ein, um unwiderruflich zu löschen: "
    ).strip()
    if step3 != entry.name:
        print(f"{DIM}Löschvorgang abgebrochen (Name stimmt nicht überein). Es wurde nichts verändert.{RESET}\n")
        return False

    deleted_files: list[str] = []
    try:
        if entry.priv_path and entry.priv_path.exists():
            entry.priv_path.unlink()
            deleted_files.append(entry.priv_path.name)
        if entry.pub_path and entry.pub_path.exists():
            entry.pub_path.unlink()
            deleted_files.append(entry.pub_path.name)
    except OSError as exc:
        print(f"{RED}Fehler beim Löschen der Dateien: {exc}{RESET}\n")
        return False

    print(f"\n{GREEN}✔ Gelöschte Dateien: {', '.join(deleted_files)}{RESET}")

    if linked_hosts and entry.priv_path:
        clean_cfg = select_option(
            f"Sollen auch die {len(linked_hosts)} verknüpften Host-Einträge aus {SSH_CONFIG} entfernt werden?",
            [
                ("Ja, Host-Einträge ebenfalls entfernen", "Verwaiste Einträge in ~/.ssh/config bereinigen"),
                ("Nein, Host-Einträge behalten", "Einträge bleiben in ~/.ssh/config stehen"),
            ],
            horizontal=True,
        )
        if clean_cfg == 0:
            target = entry.priv_path.resolve()
            blocks = parse_ssh_config()
            filtered_blocks: list[ConfigBlock] = []
            removed_count = 0
            for b in blocks:
                if b.kind == "host" and any(
                    resolve_identity_path(r) == target for r in b.get_identity_files()
                ):
                    removed_count += 1
                    continue
                filtered_blocks.append(b)
            write_ssh_config(filtered_blocks)
            print(f"{GREEN}✔ {removed_count} Host-Eintrag/Einträge aus {SSH_CONFIG} entfernt.{RESET}")

    print()
    return True


def manage_single_key(entry: KeyEntry) -> None:
    """Aktionsmenü für einen ausgewählten SSH-Key."""
    while True:
        all_keys = {k.name: k for k in discover_ssh_keys()}
        if entry.name not in all_keys:
            return
        entry = all_keys[entry.name]

        linked_hosts = get_hosts_for_key(entry.priv_path) if entry.priv_path else []
        host_summary = ", ".join(h.host_pattern for h in linked_hosts) if linked_hosts else "keine"

        print(f"\n{BOLD}{CYAN}=== Key verwalten: {entry.name} ==={RESET}")
        print(f"  {DIM}Verknüpfte Hosts: {host_summary}{RESET}\n")

        options: list[tuple[str, str]] = [
            ("Key anzeigen & kopieren", "Public Key, Fingerprint, Rechte & Details anzeigen"),
        ]
        if entry.priv_path and entry.priv_path.exists():
            options.append(
                ("Host-Name / Config-Eintrag bearbeiten", "HostName, Alias, User oder Port ändern")
            )
            options.append(
                (
                    "Neuen Host-Eintrag für diesen Key anlegen",
                    "Key für einen weiteren Server in ~/.ssh/config eintragen",
                )
            )
        options.extend([
            ("Key umbenennen", "Dateinamen & Config-Verweise anpassen"),
            ("Key löschen", "Dauerhaft entfernen (dreifache GANZSICHER?-Abfrage)"),
            ("Zurück zur Key-Übersicht", ""),
        ])

        choice = select_option(f"Aktion für '{entry.name}':", options)
        selected_label = options[choice][0]

        if selected_label == "Key anzeigen & kopieren":
            show_key_details(entry)

        elif selected_label == "Host-Name / Config-Eintrag bearbeiten":
            if not linked_hosts:
                print(f"{YELLOW}Für '{entry.name}' existiert noch kein Eintrag in {SSH_CONFIG}.{RESET}")
                create_now = select_option(
                    "Jetzt einen neuen Host-Eintrag anlegen?",
                    [("Ja", "HostName & Alias einrichten"), ("Nein", "Zurück")],
                    horizontal=True,
                )
                if create_now == 0:
                    interactive_host_setup(entry.name)
            elif len(linked_hosts) == 1:
                blocks = parse_ssh_config()
                target_alias = linked_hosts[0].host_pattern
                for idx, b in enumerate(blocks):
                    if b.kind == "host" and b.host_pattern == target_alias:
                        edit_single_host_block(idx)
                        break
            else:
                host_opts = [
                    (h.host_pattern, f"HostName: {h.get_directive('HostName') or '-'}")
                    for h in linked_hosts
                ] + [("Abbrechen", "")]
                h_idx = select_option("Welchen verknüpften Host-Eintrag bearbeiten?", host_opts)
                if h_idx < len(linked_hosts):
                    blocks = parse_ssh_config()
                    target_alias = linked_hosts[h_idx].host_pattern
                    for idx, b in enumerate(blocks):
                        if b.kind == "host" and b.host_pattern == target_alias:
                            edit_single_host_block(idx)
                            break

        elif selected_label == "Neuen Host-Eintrag für diesen Key anlegen":
            interactive_host_setup(entry.name)

        elif selected_label == "Key umbenennen":
            entry = rename_ssh_key(entry)

        elif selected_label == "Key löschen":
            if delete_ssh_key_triple_confirm(entry):
                return

        else:
            return


def manage_existing_keys_menu() -> None:
    """Listet alle vorhandenen SSH-Keys auf und öffnet deren Verwaltung."""
    while True:
        keys = discover_ssh_keys()
        if not keys:
            print(f"\n{YELLOW}Keine SSH-Keys in {SSH_DIR} gefunden.{RESET}\n")
            return

        options: list[tuple[str, str]] = []
        for k in keys:
            info = get_key_fingerprint_info(k.primary_path)
            linked = get_hosts_for_key(k.priv_path) if k.priv_path else []
            host_str = ", ".join(h.host_pattern for h in linked) if linked else "nicht in config"
            status_tag = ""
            if not k.priv_path or not k.priv_path.exists():
                status_tag = " [nur .pub]"
            elif not k.pub_path or not k.pub_path.exists():
                status_tag = " [ohne .pub]"
            desc = f"{info['algo']}{status_tag} | Hosts: {host_str}"
            options.append((k.name, desc))

        options.append(("Zurück zum Hauptmenü", ""))

        print()
        choice = select_option("Vorhandenen SSH-Key auswählen:", options)
        if choice >= len(keys):
            return
        manage_single_key(keys[choice])


def create_new_key() -> None:
    """Erstellt einen neuen benannten SSH-Key und trägt ihn optional in ~/.ssh/config ein."""
    ensure_ssh_dir()

    def validate_key_name(name: str) -> str | None:
        if not re.match(r"^[a-zA-Z0-9._-]+$", name):
            return "Nur Buchstaben, Zahlen, '-', '_' und '.' erlaubt."
        if (SSH_DIR / name).exists() or (SSH_DIR / f"{name}.pub").exists():
            return f"Datei ~/.ssh/{name} existiert bereits! Bitte anderen Namen wählen."
        return None

    key_name = prompt_text(
        "Dateiname für den neuen Key (z. B. id_ed25519_server, projekt_key)",
        validator=validate_key_name,
    )

    algo_choice = select_option(
        "Verschlüsselungsmethode wählen:",
        [
            ("ed25519", "Empfohlen – modern, schnell & sicher (256-Bit)"),
            ("rsa (4096-Bit)", "Maximale Kompatibilität für ältere SSH-Server"),
            ("ecdsa (521-Bit)", "NIST Elliptic Curve (P-521)"),
        ],
    )

    algo_args = {
        0: ["-t", "ed25519"],
        1: ["-t", "rsa", "-b", "4096"],
        2: ["-t", "ecdsa", "-b", "521"],
    }[algo_choice]

    comment = prompt_text("Kommentar / Label für den Key", default=get_default_email())

    passphrase = getpass.getpass(
        f"{BOLD}{CYAN}?{RESET} Passphrase {DIM}(leer lassen für kein Passwort){RESET}: "
    )
    if passphrase:
        confirm = getpass.getpass(f"{BOLD}{CYAN}?{RESET} Passphrase wiederholen: ")
        if passphrase != confirm:
            print(f"{RED}Abbruch: Passphrasen stimmen nicht überein.{RESET}\n")
            return

    priv_path = SSH_DIR / key_name
    pub_path = SSH_DIR / f"{key_name}.pub"

    cmd = ["ssh-keygen", *algo_args, "-C", comment, "-f", str(priv_path), "-N", passphrase]
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
    except FileNotFoundError:
        print(f"{RED}Fehler: 'ssh-keygen' wurde nicht gefunden. Bitte OpenSSH installieren.{RESET}\n")
        return
    except subprocess.CalledProcessError as exc:
        print(f"{RED}Fehler beim Erstellen des Keys (Exit-Code {exc.returncode}).{RESET}\n")
        return

    fix_permissions(priv_path, pub_path)
    pub_content = pub_path.read_text(encoding="utf-8").strip()

    print(f"\n{GREEN}✔ SSH-Key erfolgreich erstellt:{RESET}")
    print(f"  Private Key: {DIM}{priv_path}{RESET}")
    print(f"  Public Key:  {DIM}{pub_path}{RESET}")

    add_cfg = select_option(
        "Soll der Key direkt in ~/.ssh/config eingetragen werden?",
        [
            ("Ja", "HostName & optionalen Alias sofort einrichten (Empfohlen)"),
            ("Nein", "Nur Key-Dateien behalten"),
        ],
        horizontal=True,
    )

    host_alias = "<zielserver>"
    user = getpass.getuser()
    if add_cfg == 0:
        host_alias, user = interactive_host_setup(key_name)

    copied = copy_to_clipboard(pub_content)
    clip_hint = f" {GREEN}(bereits in die Zwischenablage kopiert!){RESET}" if copied else ""

    print(f"\n{BOLD}Generierter Public Key:{RESET}{clip_hint}")
    print(f"{CYAN}{pub_content}{RESET}\n")
    print(f"{BOLD}Nächste Schritte:{RESET}")
    print(
        "  1. Public Key auf dem Zielsystem hinterlegen "
        "(z. B. in ~/.ssh/authorized_keys oder den Kontoeinstellungen)."
    )
    if add_cfg == 0:
        print(f"  2. Verbindung testen: {CYAN}ssh {host_alias}{RESET}\n")
    else:
        print(f"  2. Verbindung testen: {CYAN}ssh -i {priv_path} {user}@{host_alias}{RESET}\n")