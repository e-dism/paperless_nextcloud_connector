#!/usr/bin/env bash
#
# deploy-proxmox-lxc.sh — Erstellt einen LXC-Container in Proxmox VE,
# richtet den paperless-nextcloud-connector ein und installiert einen
# systemd-Service.
#
# Voraussetzungen:
#   - Ausführung auf dem Proxmox-Host (als root)
#   - Debian-Template vorhanden: pveam list local
#   - Git-Repo unter einer URL erreichbar (lokal oder remote)
#
# Usage:
#   ./deploy-proxmox-lxc.sh --ctid 150 --repo-url https://github.com/user/repo.git
#   ./deploy-proxmox-lxc.sh --ctid 150 --repo-path /mnt/pve/shared/repo
#   ./deploy-proxmox-lxc.sh --help
#
# Optionen:
#   --ctid ID          Container-ID (Default: nächste freie ID auf dem Node)
#   --repo-url URL     Git-Repo-URL (clone via HTTPS/SSH)
#                      (Default: https://github.com/e-dism/paperless_nextcloud_connector.git)
#   --repo-path PATH   Lokaler Pfad zum Repo (copy, z.B. NFS-Mount; überschreibt --repo-url)
#   --hostname NAME    Hostname des Containers (Standard: paperless-connector)
#   --ip ADDR/CIDR     Statische IP (z.B. 192.168.0.150/24, Default: DHCP)
#   --gateway IP       Gateway (bei statischer IP, Default: 192.168.0.1)
#   --storage NAME     Proxmox Storage für RootFS
#                      (Default: aktives Storage mit rootfs-Content, local-lvm bevorzugt)
#   --cores N          Anzahl CPU-Kerne (Default: 1)
#   --memory MB        RAM in MB (Default: 512)
#   --disk GB          RootFS-Größe in GB (Default: 2)
#   --config FILE      Pfad zur config.yaml (kopiert in den Container)
#   --env FILE         Pfad zur .env (kopiert in den Container)
#   --unprivileged 0|1  Unprivileged Container (Default: 1)
#   --start            Container nach Einrichtung starten
#   --webapp yes|no    WebApp zusätzlich installieren (Default: ja; --webapp no zum Deaktivieren)
#   --admin-user NAME  Admin-Benutzername der WebApp (Default: interaktiv nachfragen)
#   --admin-password P Admin-Passwort der WebApp (Default: interaktiv, verdeckt nachfragen;
#                      nicht-interaktiv wird ein Passwort generiert und nur in die .env
#                      (chmod 600) geschrieben, nicht ins Log)
#   --allowed-ips LIST Kommagetrennte IPs/Netzwerke, die auf die WebApp zugreifen dürfen
#                      (z.B. "192.168.1.0/24,10.0.0.5"; leer = keine Einschränkung).
#                      Wird in config.yaml als webapp.allowed_ips eingetragen.
#   --webapp-tls yes|no|ask  WebApp per TLS/HTTPS ausliefern (Default: no; interaktiv wird
#                      nachgefragt). Zertifikat/Schlüssel siehe --tls-cert/--tls-key.
#   --tls-cert FILE    TLS-Zertifikat (PEM), wird in den Container kopiert
#   --tls-key FILE     TLS-Private-Key (PEM), wird in den Container kopiert
#   --root-password PW  Root-Passwort des Containers (Default: leer = Autologin an der Konsole)
#   --help             Diese Hilfe anzeigen
#
# Beispiel:
#   ./deploy-proxmox-lxc.sh \
#     --ctid 150 \
#     --repo-url https://github.com/e-dism/paperless_nextcloud_connector.git \
#     --hostname paperless-connector \
#     --ip 192.168.0.150/24 \
#     --gateway 192.168.0.1 \
#     --config ./config.yaml \
#     --env ./.env \
#     --start

set -euo pipefail

# =============================================================================
# Konfiguration (Defaults)
# =============================================================================
CTID=""
REPO_URL="https://github.com/e-dism/paperless_nextcloud_connector.git"
REPO_PATH=""
HOSTNAME="paperless-connector"
IP_CONFIG="dhcp"
GATEWAY="192.168.0.1"
STORAGE=""
STORAGE_GIVEN=false
TEMPLATE="debian-12-standard"
CORES=1
MEMORY=512
DISK_SIZE=2
CONFIG_FILE=""
ENV_FILE=""
UNPRIVILEGED=1
START_CONTAINER=false
OS_TEMPLATE=""
DRY_RUN=false
WEBAPP="ask"
WEBAPP_TLS="ask"
ALLOWED_IPS=""
TLS_CERT_FILE=""
TLS_KEY_FILE=""
ADMIN_USER=""
ADMIN_PASSWORD=""
ROOT_PASSWORD=""

# =============================================================================
# Hilfsfunktionen
# =============================================================================
log()  { echo -e "\033[0;32m[INFO]\033[0m $*"; }
warn() { echo -e "\033[1;33m[WARN]\033[0m $*" >&2; }
err()  { echo -e "\033[0;31m[ERROR]\033[0m $*" >&2; exit 1; }

# Führt einen Befehl aus oder zeigt ihn im Dry-Run-Modus
run() {
    if [[ "$DRY_RUN" == true ]]; then
        echo -e "\033[0;36m[DRY-RUN]\033[0m $*"
    else
        "$@"
    fi
}

# pct-Wrapper für Dry-Run
pct_run() {
    if [[ "$DRY_RUN" == true ]]; then
        echo -e "\033[0;36m[DRY-RUN]\033[0m pct $*"
    else
        pct "$@"
    fi
}

# pct exec Wrapper für Dry-Run
pct_exec() {
    local ctid="$1"; shift
    if [[ "$DRY_RUN" == true ]]; then
        echo -e "\033[0;36m[DRY-RUN]\033[0m pct exec $ctid -- $*"
    else
        pct exec "$ctid" -- "$@"
    fi
}

# Ja/Nein-Abfrage; default=yes -> [J/n], sonst [j/N]
ask_yes_no() {
    local prompt="$1" default="$2" answer
    while true; do
        if [[ "$default" == "yes" ]]; then
            read -r -p "$prompt [J/n]: " answer || err "Keine Eingabe möglich (stdin nicht interaktiv?)."
            answer="${answer:-j}"
        else
            read -r -p "$prompt [j/N]: " answer || err "Keine Eingabe möglich (stdin nicht interaktiv?)."
            answer="${answer:-n}"
        fi
        case "${answer,,}" in
            j|ja|y|yes) return 0 ;;
            n|nein)     return 1 ;;
            *) echo "Bitte mit j oder n antworten." ;;
        esac
    done
}

# Aktive Storages mit rootfs-Content auflisten (für Erkennung und Auswahl)
list_rootfs_storages() {
    if [[ "$DRY_RUN" == true ]]; then
        echo "local-lvm"
        return
    fi
    local s
    s=$(pvesm status --content rootfs 2>/dev/null | awk '$3=="active" {print $1}' || true)
    if [[ -z "$s" ]]; then
        # Fallback: alle aktiven Storages
        s=$(pvesm status 2>/dev/null | awk '$3=="active" {print $1}' || true)
    fi
    echo "$s"
}

# Default-Storage ermitteln: aktives Storage, das rootfs-Content unterstützt;
# local-lvm wird bevorzugt, falls vorhanden
default_storage() {
    if [[ "$DRY_RUN" == true ]]; then
        warn "Dry-Run-Modus: Storage 'local-lvm' angenommen."
        echo "local-lvm"
        return
    fi
    local storages
    storages=$(list_rootfs_storages)
    if [[ -z "$storages" ]]; then
        err "Kein aktives Storage gefunden (pvesm status). Bitte --storage angeben."
    fi
    if grep -qx "local-lvm" <<<"$storages"; then
        echo "local-lvm"
    else
        head -1 <<<"$storages"
    fi
}

# Nächste freie ID auf dem Proxmox-Node (ab 100); VMs und Container teilen
# sich denselben ID-Pool, daher werden pct list UND qm list berücksichtigt
next_free_ctid() {
    if [[ "$DRY_RUN" == true ]]; then
        warn "Dry-Run-Modus: Nächste freie ID geschätzt (100)."
        echo "100"
        return
    fi
    { pct list 2>/dev/null; qm list 2>/dev/null; } | awk '$1 ~ /^[0-9]+$/ { if ($1+0 > m) m=$1+0 } END { print (m < 100 ? 100 : m+1) }'
}

# Wert abfragen; Enter übernimmt den Default
ask_value() {
    local prompt="$1" var="$2" default="$3" v
    read -r -p "$prompt [$default]: " v || err "Keine Eingabe möglich (stdin nicht interaktiv?)."
    printf -v "$var" '%s' "${v:-$default}"
}

# Eingabe mit TAB-Vervollständigung (ähnlich Ubuntu-Shell): TAB ergänzt auf den
# gemeinsamen Präfix der Treffer, erneutes TAB listet alle Treffer.
# return 0 bei Enter, 1 bei EOF (nicht-interaktives stdin).
ask_complete() {
    local prompt="$1" var="$2" candidates="$3"
    local input="" c completions prefix terminated=false tty=false c2 _esc
    [[ -t 1 ]] && tty=true
    printf '%s' "$prompt"
    while IFS= read -rsn1 c; do
        # read -n1 liefert Enter als leeres Zeichen
        if [[ -z "$c" ]]; then
            terminated=true
            [[ "$tty" == true ]] && printf '\n'
            break
        fi
        case "$c" in
            $'\x03')
                # Ctrl-C: sauber abbrechen
                [[ "$tty" == true ]] && printf '\n'
                exit 130
                ;;
            $'\x1b')
                # ESC-Sequenz (z. B. Pfeiltasten) verwerfen
                read -rsn2 -t 0.1 _esc || true
                ;;
            $'\t')
                completions=$(compgen -W "$candidates" -- "$input")
                if [[ -z "$completions" ]]; then
                    [[ "$tty" == true ]] && printf '\a'
                elif [[ $(wc -w <<<"$completions") -eq 1 ]]; then
                    input="$completions"
                else
                    # längster gemeinsamer Präfix aller Treffer
                    prefix=""
                    local first=true
                    while read -r c2; do
                        if [[ "$first" == true ]]; then
                            prefix="$c2"; first=false
                        else
                            while [[ "$c2" != "$prefix"* ]]; do prefix="${prefix%?}"; done
                        fi
                    done <<<"$completions"
                    if [[ -n "$prefix" && "$prefix" != "$input" ]]; then
                        input="$prefix"
                    else
                        [[ "$tty" == true ]] && printf '\n%s\n' $completions
                    fi
                fi
                [[ "$tty" == true ]] && printf '\r\033[K%s%s' "$prompt" "$input"
                ;;
            $'\x7f'|$'\x08')
                input="${input%?}"
                [[ "$tty" == true ]] && printf '\r\033[K%s%s' "$prompt" "$input"
                ;;
            *)
                input+="$c"
                [[ "$tty" == true ]] && printf '%s' "$c"
                ;;
        esac
    done
    printf -v "$var" '%s' "$input"
    [[ "$terminated" == true ]]
}

# Fragt explizit nach dem Storage (mit TAB-Vervollständigung) und listet die Optionen
ask_storage() {
    local avail_storages
    avail_storages=$(list_rootfs_storages)
    ask_complete "Storage (verfügbar: $(paste -sd' ' <<<"$avail_storages")) [$STORAGE]: " STORAGE "$avail_storages" \
        || err "Keine Eingabe möglich (stdin nicht interaktiv?)."
}

# Ohne --storage nach dem Storage fragen — unabhängig davon, ob stdin ein TTY ist
# (z. B. bash -c "$(curl ...)" via ssh). Bei EOF/nicht-interaktivem stdin wird das
# auto-erkannte Storage verwendet.
ask_storage_optional() {
    if [[ "$DRY_RUN" == true || "$STORAGE_GIVEN" == true ]]; then
        return
    fi
    local avail_storages v
    avail_storages=$(list_rootfs_storages)
    if ask_complete "Storage (verfügbar: $(paste -sd' ' <<<"$avail_storages")) [$STORAGE]: " v "$avail_storages"; then
        STORAGE="${v:-$STORAGE}"
        log "Storage gewählt: $STORAGE"
    else
        log "Keine Eingabe möglich — verwende erkanntes Storage: $STORAGE"
    fi
}

# Zeigt die Standard-Einstellungen an und fragt, ob sie übernommen werden sollen
interactive_config() {
    log "=== Standard-Einstellungen ==="
    log "Container-ID:  $CTID (nächste freie ID auf diesem Node)"
    log "Hostname:      $HOSTNAME"
    log "Template:      $OS_TEMPLATE"
    log "Storage:       $STORAGE"
    log "IP:            $IP_CONFIG"
    log "Gateway:       $GATEWAY"
    log "CPU/Memory:    $CORES Cores / ${MEMORY}MB"
    log "Disk:          ${DISK_SIZE}GB"
    log "Unprivileged:  $UNPRIVILEGED"
    [[ -n "$REPO_URL"  ]] && log "Repo-URL:      $REPO_URL"
    [[ -n "$REPO_PATH" ]] && log "Repo-Pfad:     $REPO_PATH"
    log "==============================="
    if ask_yes_no "Diese Standard-Einstellungen verwenden?" "yes"; then
        return
    fi
    log "Einstellungen anpassen (Enter übernimmt jeweils den vorgeschlagenen Wert):"
    ask_value "Container-ID"        CTID         "$CTID"
    ask_value "Hostname"            HOSTNAME     "$HOSTNAME"
    ask_value "IP (ADDR/CIDR|dhcp)" IP_CONFIG    "$IP_CONFIG"
    ask_value "Gateway"             GATEWAY      "$GATEWAY"
    # Ohne --storage explizit nach dem Storage fragen
    [[ "$STORAGE_GIVEN" == false ]] && ask_storage
    ask_value "CPU-Kerne"           CORES        "$CORES"
    ask_value "RAM in MB"           MEMORY       "$MEMORY"
    ask_value "Disk in GB"          DISK_SIZE    "$DISK_SIZE"
    if ask_yes_no "Unprivileged (no|yes)" "yes"; then UNPRIVILEGED=1; else UNPRIVILEGED=0; fi
    if [[ -z "$REPO_PATH" ]]; then
        ask_value "Git-Repo-URL (clone via HTTPS/SSH)" REPO_URL "$REPO_URL"
    fi
}

# Admin-Zugang für die WebApp abfragen (falls nicht per Option vorgegeben)
ask_admin_credentials() {
    if [[ -z "$ADMIN_USER" ]]; then
        if [[ -t 0 ]]; then
            read -r -p "Admin-Benutzername für die WebApp [admin]: " ADMIN_USER || true
            ADMIN_USER="${ADMIN_USER:-admin}"
        else
            ADMIN_USER="admin"
            warn "Kein --admin-user angegeben und stdin nicht interaktiv — verwende 'admin'."
        fi
    fi
    if [[ -z "$ADMIN_PASSWORD" ]]; then
        if [[ -t 0 ]]; then
            while true; do
                read -r -s -p "Admin-Passwort für die WebApp: " ADMIN_PASSWORD || err "Keine Eingabe möglich (stdin nicht interaktiv?)."
                echo
                [[ -n "$ADMIN_PASSWORD" ]] && break
                echo "Das Passwort darf nicht leer sein."
            done
        else
            # nicht-interaktiv: zufälliges Passwort generieren (wird nur in die .env
            # mit chmod 600 geschrieben, nie ins Log/Protokoll ausgegeben)
            ADMIN_PASSWORD="$(head -c 24 /dev/urandom | base64 | tr -dc 'a-zA-Z0-9')"
            log "Kein --admin-password angegeben — Passwort wurde generiert und wird nur in die .env (chmod 600) eingetragen."
        fi
    fi
}

usage() {
    awk 'NR==1{next} /^# Beispiel:/{exit} {sub(/^# ?/,""); print}' "$0"
    exit 0
}

require_root() {
    if [[ "$DRY_RUN" == true ]]; then
        warn "Dry-Run-Modus: Root-Prüfung übersprungen."
    else
        [[ $EUID -eq 0 ]] || err "Dieses Script muss als root ausgeführt werden (Proxmox-Host)."
    fi
}

require_pve() {
    if [[ "$DRY_RUN" == true ]]; then
        warn "Dry-Run-Modus: pct-Prüfung übersprungen."
    else
        command -v pct &>/dev/null || err "pct nicht gefunden — läuft dieses Script auf einem Proxmox VE Host?"
    fi
}

check_ctid_free() {
    if [[ "$DRY_RUN" == true ]]; then
        warn "Dry-Run-Modus: CTID-Verfügbarkeitsprüfung übersprungen."
        return
    fi
    if pct status "$CTID" &>/dev/null; then
        err "Container-ID $CTID ist bereits vergeben."
    fi
    if qm status "$CTID" &>/dev/null; then
        err "Die ID $CTID wird bereits von einer VM verwendet (VMs und Container teilen sich den ID-Pool)."
    fi
}

# Sucht nach einem verfügbaren Debian-Template und setzt OS_TEMPLATE
# Listet die tatsächlich heruntergeladenen OS-Images (als Volids, z. B.
# local:vztmpl/debian-13-standard_13.6-1_amd64.tar.zst) — nur diese kann
# pct create verwenden ("pveam available" listet auch nicht heruntergeladene)
list_os_images() {
    {
        pveam list local 2>/dev/null | awk 'NR>1 && $1 ~ /:vztmpl\// {print $1}'
        ls /var/lib/vz/template/cache/ 2>/dev/null | sed 's|^|local:vztmpl/|' || true
    } | sort -u
}

# Architektur des Nodes im Image-Namen-Schema (x86_64 -> amd64, aarch64 -> arm64)
node_arch() {
    case "$(uname -m)" in
        x86_64)  echo amd64 ;;
        aarch64) echo arm64 ;;
        *)       uname -m ;;
    esac
}

# Default-OS-Image: Debian mit der höchsten Versionsnummer passend zur Node-Architektur
default_os_image() {
    local images="$1" arch base arch_matches
    arch=$(node_arch)
    base=$(grep -i 'debian' <<<"$images" || true)
    [[ -z "$base" ]] && base="$images"
    arch_matches=$(grep "_${arch}\\." <<<"$base" || true)
    [[ -n "$arch_matches" ]] && base="$arch_matches"
    sort -V <<<"$base" | tail -1
}

find_template() {
    if [[ "$DRY_RUN" == true ]]; then
        OS_TEMPLATE="local:vztmpl/debian-12-standard"
        warn "Dry-Run-Modus: Template-Suche übersprungen (angenommen: debian-12-standard)."
        return
    fi
    local images default_img choice answer dl_default avail_debian arch_matches
    images=$(list_os_images)
    if [[ -z "$(grep -i 'debian' <<<"$images" || true)" ]]; then
        # Kein heruntergeladenes Debian-Image -> Nachladen anbieten (Default aus
        # pveam available: höchste Debian-Version passend zur Node-Architektur)
        avail_debian=$(pveam available 2>/dev/null | awk '$1=="system" {print $2}' | grep -i '^debian-' || true)
        arch_matches=$(grep "_$(node_arch)\\." <<<"$avail_debian" || true)
        [[ -n "$arch_matches" ]] && avail_debian="$arch_matches"
        dl_default=$(sort -V <<<"$avail_debian" | tail -1)
        [[ -n "$dl_default" ]] || dl_default="$TEMPLATE"
        answer=""
        if read -r -p "Kein heruntergeladenes Debian-Image gefunden. Soll '$dl_default' jetzt nachgeladen werden (pveam update && pveam download local $dl_default)? [J/n]: " answer; then
            answer="${answer:-j}"
        else
            answer="n"
        fi
        case "${answer,,}" in
            j|ja|y|yes)
                log "Lade Image '$dl_default' nach..."
                pveam update
                pveam download local "$dl_default"
                ;;
        esac
        images=$(list_os_images)
    fi
    if [[ -z "$images" ]]; then
        err "Keine OS-Images auf dem Node gefunden. Manuell nachladen: pveam update && pveam download local $TEMPLATE"
    fi
    # Anzeige und TAB-Completion über die nackten Dateinamen (ohne local:vztmpl/)
    local names
    names=$(sed 's|^local:vztmpl/||' <<<"$images")
    default_img=$(default_os_image "$names")
    [[ -n "$default_img" ]] || default_img=$(head -1 <<<"$names")
    log "Verfügbare OS-Images auf dem Node (heruntergeladen):"
    while read -r img; do log "  - $img"; done <<<"$names"
    if ask_complete "Welches OS-Image verwenden? [$default_img]: " choice "$names"; then
        choice="${choice:-$default_img}"
    else
        choice="$default_img"
        log "Keine Eingabe möglich — verwende Default: $choice"
    fi
    if ! grep -qx -- "$choice" <<<"$names"; then
        err "OS-Image '$choice' ist auf diesem Node nicht verfügbar."
    fi
    OS_TEMPLATE="local:vztmpl/$choice"
    log "Verwende Template: $OS_TEMPLATE"
}

# =============================================================================
# Argument-Parsing
# =============================================================================
while [[ $# -gt 0 ]]; do
    case "$1" in
        --ctid)         CTID="$2"; shift 2 ;;
        --repo-url)     REPO_URL="$2"; shift 2 ;;
        --repo-path)    REPO_PATH="$2"; REPO_URL=""; shift 2 ;;
        --hostname)     HOSTNAME="$2"; shift 2 ;;
        --ip)           IP_CONFIG="$2"; shift 2 ;;
        --gateway)      GATEWAY="$2"; shift 2 ;;
        --storage)      STORAGE="$2"; STORAGE_GIVEN=true; shift 2 ;;
        --cores)        CORES="$2"; shift 2 ;;
        --memory)       MEMORY="$2"; shift 2 ;;
        --disk)         DISK_SIZE="$2"; shift 2 ;;
        --config)       CONFIG_FILE="$2"; shift 2 ;;
        --env)          ENV_FILE="$2"; shift 2 ;;
        --unprivileged) UNPRIVILEGED="$2"; shift 2 ;;
        --start)        START_CONTAINER=true; shift ;;
        --webapp)       WEBAPP="$2"; shift 2 ;;
        --admin-user)   ADMIN_USER="$2"; shift 2 ;;
        --admin-password) ADMIN_PASSWORD="$2"; shift 2 ;;
        --allowed-ips)  ALLOWED_IPS="$2"; shift 2 ;;
        --webapp-tls)   WEBAPP_TLS="$2"; shift 2 ;;
        --tls-cert)     TLS_CERT_FILE="$2"; shift 2 ;;
        --tls-key)      TLS_KEY_FILE="$2"; shift 2 ;;
        --root-password)  ROOT_PASSWORD="$2"; shift 2 ;;
        --dry-run)      DRY_RUN=true; shift ;;
        --help|-h)      usage ;;
        *) err "Unbekannte Option: $1 (siehe --help)" ;;
    esac
done

# =============================================================================
# Validierung
# =============================================================================
require_root
require_pve

# Storage: ohne --storage ein geeignetes aktives Storage automatisch ermitteln
if [[ -z "$STORAGE" ]]; then
    STORAGE="$(default_storage)"
    log "Kein --storage angegeben — ermitteltes Storage: $STORAGE"
fi
ask_storage_optional

find_template

# Container-ID: ohne --ctid die nächste freie ID auf dem Node vorschlagen
if [[ -z "$CTID" ]]; then
    CTID="$(next_free_ctid)"
    log "Keine --ctid angegeben — Vorschlag (nächste freie ID): $CTID"
fi

# Interaktiv: Standard-Einstellungen anzeigen und fragen, ob sie übernommen werden
if [[ -t 0 && "$DRY_RUN" == false ]]; then
    interactive_config
fi

[[ -n "$REPO_URL" || -n "$REPO_PATH" ]] || err "Entweder --repo-url oder --repo-path angeben."
[[ -z "$REPO_URL" || -z "$REPO_PATH" ]] || err "Nicht beide angeben: --repo-url ODER --repo-path."

check_ctid_free

# =============================================================================
# WebApp-Abfrage (interaktiv, falls nicht per Option vorgegeben)
# =============================================================================
case "$WEBAPP" in
    yes|no) ;;
    ask)
        if [[ "$DRY_RUN" == true ]]; then
            warn "Dry-Run-Modus: WebApp-Abfrage übersprungen (Default: ja)."
            WEBAPP="yes"
        elif [[ -t 0 ]]; then
            if ask_yes_no "Soll die WebApp zusätzlich installiert werden?" "yes"; then
                WEBAPP="yes"
            else
                WEBAPP="no"
            fi
        else
            # nicht-interaktiv: Default ist ja
            WEBAPP="yes"
        fi
        ;;
    *) err "Ungültiger Wert für --webapp: $WEBAPP (erlaubt: yes|no|ask)" ;;
esac

if [[ "$WEBAPP" == "yes" ]]; then
    ask_admin_credentials

    # TLS/HTTPS für die WebApp (optional; Default: nein)
    case "$WEBAPP_TLS" in
        yes|no) ;;
        ask)
            if [[ "$DRY_RUN" == true ]]; then
                WEBAPP_TLS="no"
            elif [[ -t 0 ]]; then
                if ask_yes_no "Soll die WebApp per TLS/HTTPS (https) ausgeliefert werden?" "no"; then
                    WEBAPP_TLS="yes"
                else
                    WEBAPP_TLS="no"
                fi
            else
                WEBAPP_TLS="no"
            fi
            ;;
        *) err "Ungültiger Wert für --webapp-tls: $WEBAPP_TLS (erlaubt: yes|no|ask)" ;;
    esac
    if [[ "$WEBAPP_TLS" == "yes" ]]; then
        if [[ -z "$TLS_CERT_FILE" || -z "$TLS_KEY_FILE" ]]; then
            if [[ -t 0 && "$DRY_RUN" == false ]]; then
                ask_value "Pfad zum TLS-Zertifikat (PEM)" TLS_CERT_FILE ""
                ask_value "Pfad zum TLS-Private-Key (PEM)" TLS_KEY_FILE ""
            fi
        fi
        [[ -n "$TLS_CERT_FILE" && -f "$TLS_CERT_FILE" ]] || err "--webapp-tls yes erfordert ein gültiges --tls-cert FILE."
        [[ -n "$TLS_KEY_FILE" && -f "$TLS_KEY_FILE" ]] || err "--webapp-tls yes erfordert ein gültiges --tls-key FILE."
    fi
fi

# Root-Passwort für den Container abfragen (nur interaktiv; leer = Autologin ohne Passwort)
if [[ -z "$ROOT_PASSWORD" && "$DRY_RUN" == false && -t 0 ]]; then
    read -rs -p "Root-Passwort für den Container (leer = Autologin ohne Passwort): " ROOT_PASSWORD || true
    echo
fi

log "=== Konfiguration ==="
log "Container-ID:  $CTID"
log "Hostname:      $HOSTNAME"
log "Template:      $OS_TEMPLATE"
log "Storage:       $STORAGE"
log "IP:            $IP_CONFIG"
log "Gateway:       $GATEWAY"
log "CPU/Memory:    $CORES Cores / ${MEMORY}MB"
log "Disk:          ${DISK_SIZE}GB"
log "Unprivileged:  $UNPRIVILEGED"
log "WebApp:        $WEBAPP"
[[ "$WEBAPP" == "yes" ]] && log "WebApp-Admin:  $ADMIN_USER"
[[ "$WEBAPP" == "yes" && -n "$ALLOWED_IPS" ]] && log "WebApp-IP-Allowlist: $ALLOWED_IPS"
[[ "$WEBAPP" == "yes" ]] && log "WebApp-TLS:    $WEBAPP_TLS"
[[ -n "$REPO_URL"  ]] && log "Repo-URL:      $REPO_URL"
[[ -n "$REPO_PATH" ]] && log "Repo-Pfad:     $REPO_PATH"
log "======================"

# =============================================================================
# 1. Container erstellen
# =============================================================================
log "Erstelle LXC-Container $CTID ($HOSTNAME)..."

pct create "$CTID" "$OS_TEMPLATE" \
    --hostname "$HOSTNAME" \
    --storage "$STORAGE" \
    --rootfs "${STORAGE}:${DISK_SIZE}" \
    --cores "$CORES" \
    --memory "$MEMORY" \
    --swap 0 \
    --net0 "name=eth0,bridge=vmbr0,ip=$IP_CONFIG,gw=$GATEWAY,type=veth" \
    --unprivileged "$UNPRIVILEGED" \
    --features "nesting=1" \
    --onboot 1 \
    --start 1

log "Container $CTID erstellt und gestartet."

# Warte bis der Container bereit ist
log "Warte auf Container-Start..."
for i in $(seq 1 30); do
    if pct exec "$CTID" -- systemctl is-system-running &>/dev/null; then
        break
    fi
    sleep 2
done

# =============================================================================
# 2. Basis-Pakete installieren
# =============================================================================
log "Installiere Basis-Pakete (Python, uv, git, systemd)..."

pct exec "$CTID" -- bash -c '
    set -euo pipefail
    export DEBIAN_FRONTEND=noninteractive
    export LC_ALL=C
    apt-get update -qq
    apt-get install -y -qq python3 python3-venv python3-pip curl git systemd systemd-sysv

    # uv installieren (falls nicht vorhanden) — als Paket ueber pip statt
    # ungeprueftem curl|sh (Supply-Chain-Schutz)
    if ! command -v uv &>/dev/null; then
        python3 -m pip install --quiet --break-system-packages uv
        export PATH="$HOME/.local/bin:$PATH"
    fi

    # Python 3.12+ sicherstellen (Debian 12 hat 3.11, wir brauchen 3.12)
    # uv lädt automatisch die benötigte Python-Version herunter
    echo "uv installiert: $(uv --version 2>/dev/null || echo unbekannt)"
'

# =============================================================================
# 2b. Root-Passwort setzen ODER Autologin für die Proxmox-Konsole einrichten
# =============================================================================
if [[ -n "$ROOT_PASSWORD" ]]; then
    log "Setze Root-Passwort im Container (kein Autologin)..."
    printf 'root:%s\n' "$ROOT_PASSWORD" | pct_exec "$CTID" chpasswd
else
    log "Kein Root-Passwort angegeben — richte Autologin (root) für die Proxmox-Konsole ein..."

    pct exec "$CTID" -- bash -c "
        set -euo pipefail
        # Drop-in fuer alle Konsolen-getty-Einheiten. Wichtig: die Proxmox-WebUI
        # hängt am Container-pts (container-getty@N) — dafür das Template
        # container-getty@.service überschreiben.
        for unit in console-getty.service getty@tty1.service container-getty@tty1.service container-getty@.service; do
            d=\"/etc/systemd/system/\$unit.d\"
            mkdir -p \"\$d\"
            cat > \"\$d/autologin.conf\" << 'AUTOLOGINEOF'
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin root --noclear %I \$TERM
AUTOLOGINEOF
        done
        systemctl daemon-reload
        for unit in console-getty.service getty@tty1.service container-getty@tty1.service; do
            systemctl restart \"\$unit\" 2>/dev/null || true
        done
        systemctl restart 'container-getty@*.service' 2>/dev/null || true
        if systemctl cat console-getty.service container-getty@1.service 2>/dev/null | grep -q -- '--autologin'; then
            echo 'Autologin aktiv (console-getty.service / container-getty@*.service).'
        else
            echo 'WARN: Autologin-Drop-in nicht wirksam — bitte systemctl cat console-getty.service im Container pruefen.'
        fi
    "
fi

# =============================================================================
# 3. Repo übertragen
# ============================================================================
log "Übertrage Repository..."

CONTAINER_APP_DIR="/opt/paperless-nextcloud-connector"

if [[ -n "$REPO_URL" ]]; then
    log "Clone von $REPO_URL..."
    pct exec "$CTID" -- bash -c "
        set -euo pipefail
        mkdir -p '$CONTAINER_APP_DIR'
        git clone --depth 1 '$REPO_URL' '$CONTAINER_APP_DIR' 2>/dev/null || {
            # Falls der Ordner schon existiert (re-run), pull stattdessen
            cd '$CONTAINER_APP_DIR'
            git pull
        }
    "
elif [[ -n "$REPO_PATH" ]]; then
    log "Kopiere von lokalem Pfad $REPO_PATH..."
    # Erstelle Verzeichnis im Container
    pct exec "$CTID" -- mkdir -p "$CONTAINER_APP_DIR"
    # Kopiere Dateien via pct push (oder tar über stdin)
    tar czf - -C "$REPO_PATH" \
        --exclude='.venv' \
        --exclude='__pycache__' \
        --exclude='*.pyc' \
        --exclude='.git' \
        --exclude='docs/build' \
        . | pct exec "$CTID" -- tar xzf - -C "$CONTAINER_APP_DIR"
fi

log "Repository übertragen nach $CONTAINER_APP_DIR"

# =============================================================================
# 3b. update-Befehl im Container installieren (/usr/local/bin/update)
# =============================================================================
pct exec "$CTID" -- bash -c "
    cat > /usr/local/bin/update << 'WRAPEOF'
#!/usr/bin/env bash
# Aktualisiert den paperless-nextcloud-connector im Container (GitHub main).
exec '$CONTAINER_APP_DIR/deploy/update' "\$@"
WRAPEOF
    chmod 755 /usr/local/bin/update
"
log "Befehl 'update' installiert (/usr/local/bin/update -> $CONTAINER_APP_DIR/deploy/update)"

# =============================================================================
# 4. Konfiguration übertragen (.env und config.yaml)
# =============================================================================
if [[ -n "$ENV_FILE" && -f "$ENV_FILE" ]]; then
    log "Kopiere .env..."
    pct push "$CTID" "$ENV_FILE" "$CONTAINER_APP_DIR/.env"
    pct exec "$CTID" -- chmod 600 "$CONTAINER_APP_DIR/.env"
else
    warn "Keine .env angegeben (--env). Bitte manuell erstellen!"
    pct exec "$CTID" -- cp "$CONTAINER_APP_DIR/.env.example" "$CONTAINER_APP_DIR/.env" 2>/dev/null || true
fi

if [[ -n "$CONFIG_FILE" && -f "$CONFIG_FILE" ]]; then
    log "Kopiere config.yaml..."
    pct push "$CTID" "$CONFIG_FILE" "$CONTAINER_APP_DIR/config.yaml"
else
    warn "Keine config.yaml angegeben (--config). Bitte manuell anpassen!"
fi

# =============================================================================
# 4b. Admin-Zugang für die WebApp in die .env eintragen
# =============================================================================
if [[ "$WEBAPP" == "yes" ]]; then
    log "Trage WebApp-Admin-Zugang in die .env ein (Benutzer: $ADMIN_USER)..."
    ENV_SNIPPET="$(mktemp)"
    {
        printf 'PNC_ADMIN_USERNAME="%s"\n' "$(printf '%s' "$ADMIN_USER" | sed 's/\\/\\\\/g; s/"/\\"/g')"
        printf 'PNC_ADMIN_PASSWORD="%s"\n' "$(printf '%s' "$ADMIN_PASSWORD" | sed 's/\\/\\\\/g; s/"/\\"/g')"
    } > "$ENV_SNIPPET"
    pct_run push "$CTID" "$ENV_SNIPPET" /tmp/pnc-webapp.env
    rm -f "$ENV_SNIPPET"
    pct_exec "$CTID" bash -c "
        set -euo pipefail
        cd '$CONTAINER_APP_DIR'
        # Config-Dateien anlegen, falls nicht vorhanden (aus den Beispielen)
        [[ -f .env ]] || cp .env.example .env
        [[ -f config.yaml ]] || cp config.example.yaml config.yaml
        sed -i '/^PNC_ADMIN_USERNAME=/d; /^PNC_ADMIN_PASSWORD=/d' .env 2>/dev/null || true
        cat /tmp/pnc-webapp.env >> .env
        rm -f /tmp/pnc-webapp.env
        chmod 600 .env
    "
    log "Config-Dateien (.env/config.yaml) angelegt bzw. aktualisiert; PNC_ADMIN_USERNAME/PNC_ADMIN_PASSWORD in .env eingetragen."
fi

# =============================================================================
# 5. Python-Umgebung einrichten (uv sync)
# =============================================================================
log "Richte Python-Umgebung ein (uv sync)..."

pct exec "$CTID" -- bash -c "
    set -euo pipefail
    export PATH=\"\$HOME/.local/bin:\$PATH\"
    cd '$CONTAINER_APP_DIR'
    uv sync --no-dev
    echo 'uv sync abgeschlossen.'
"

# =============================================================================
# 5b. WebApp-Sicherheitseinstellungen (IP-Allowlist, TLS) in config.yaml eintragen
# =============================================================================
if [[ "$WEBAPP" == "yes" && ( -n "$ALLOWED_IPS" || "$WEBAPP_TLS" == "yes" ) ]]; then
    log "Trage WebApp-Sicherheitseinstellungen in config.yaml ein (allowed_ips/tls)..."
    if [[ "$WEBAPP_TLS" == "yes" ]]; then
        pct_run push "$CTID" "$TLS_CERT_FILE" /etc/ssl/pnc-webapp-cert.pem
        pct_run push "$CTID" "$TLS_KEY_FILE" /etc/ssl/pnc-webapp-key.pem
        pct_exec "$CTID" -- bash -c "chmod 644 /etc/ssl/pnc-webapp-cert.pem; chmod 600 /etc/ssl/pnc-webapp-key.pem"
    fi
    pct_exec "$CTID" -- bash -c "
        set -euo pipefail
        cd '$CONTAINER_APP_DIR'
        [[ -f config.yaml ]] || cp config.example.yaml config.yaml
        TLS_ENABLED='$WEBAPP_TLS' ALLOWED_IPS='$ALLOWED_IPS' \
            .venv/bin/python - << 'PYEOF'
import os
import yaml

path = 'config.yaml'
with open(path, 'r', encoding='utf-8') as f:
    cfg = yaml.safe_load(f) or {}
if not isinstance(cfg, dict):
    cfg = {}
webapp = cfg.get('webapp') if isinstance(cfg.get('webapp'), dict) else {}
if os.environ.get('ALLOWED_IPS'):
    webapp['allowed_ips'] = [s.strip() for s in os.environ['ALLOWED_IPS'].split(',') if s.strip()]
if os.environ.get('TLS_ENABLED') == 'yes':
    webapp['tls_enabled'] = True
    webapp['tls_cert'] = '/etc/ssl/pnc-webapp-cert.pem'
    webapp['tls_key'] = '/etc/ssl/pnc-webapp-key.pem'
else:
    webapp['tls_enabled'] = False
cfg['webapp'] = webapp
with open(path, 'w', encoding='utf-8') as f:
    yaml.safe_dump(cfg, f, allow_unicode=True, sort_keys=False)
PYEOF
        chmod 600 config.yaml
    "
    log "config.yaml aktualisiert (webapp.allowed_ips / webapp.tls_*)."
fi

# =============================================================================
# 6. Systemd-Service erstellen
# =============================================================================
log "Erstelle systemd-Service..."

pct exec "$CTID" -- bash -c "
    set -euo pipefail

    # Service-Datei erstellen
    cat > /etc/systemd/system/paperless-connector.service << 'SERVICEEOF'
[Unit]
Description=Paperless-Nextcloud Connector
Documentation=https://github.com/e-dism/paperless_nextcloud_connector
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=root
WorkingDirectory=$CONTAINER_APP_DIR
EnvironmentFile=$CONTAINER_APP_DIR/.env
ExecStart=$CONTAINER_APP_DIR/.venv/bin/paperless-nextcloud-connector watch --config $CONTAINER_APP_DIR/config.yaml
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

# Sicherheit
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths=$CONTAINER_APP_DIR
PrivateTmp=true

[Install]
WantedBy=multi-user.target
SERVICEEOF

    # Service aktivieren und starten
    systemctl daemon-reload
    systemctl enable paperless-connector.service
    systemctl restart paperless-connector.service

    echo 'Service-Status:'
    systemctl status paperless-connector.service --no-pager || true
"

# =============================================================================
# 6b. WebApp als systemd-Service (enabled -> startet automatisch mit dem Container)
# =============================================================================
if [[ "$WEBAPP" == "yes" ]]; then
    log "Erstelle systemd-Service für die WebApp..."

    pct exec "$CTID" -- bash -c "
        set -euo pipefail

        cat > /etc/systemd/system/paperless-connector-webapp.service << 'SERVICEEOF'
[Unit]
Description=Paperless-Nextcloud Connector WebApp
Documentation=https://github.com/e-dism/paperless_nextcloud_connector
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=root
WorkingDirectory=$CONTAINER_APP_DIR
EnvironmentFile=$CONTAINER_APP_DIR/.env
ExecStart=$CONTAINER_APP_DIR/.venv/bin/paperless-nextcloud-connector serve --host 0.0.0.0 --port 8080 --db $CONTAINER_APP_DIR/connector.db
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

# Sicherheit
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths=$CONTAINER_APP_DIR
PrivateTmp=true

[Install]
WantedBy=multi-user.target
SERVICEEOF

        systemctl daemon-reload
        systemctl enable paperless-connector-webapp.service
        systemctl restart paperless-connector-webapp.service

        echo 'WebApp-Service-Status:'
        systemctl status paperless-connector-webapp.service --no-pager || true
    "
fi

# =============================================================================
# 7. Abschluss
# ============================================================================
log ""
log "=========================================="
log "  Installation abgeschlossen!"
log "=========================================="
log "Container-ID:  $CTID"
log "Hostname:      $HOSTNAME"
log "App-Verzeichnis: $CONTAINER_APP_DIR"
log ""
if [[ "$WEBAPP" == "yes" ]]; then
    WEBAPP_SCHEME="http"
    [[ "$WEBAPP_TLS" == "yes" ]] && WEBAPP_SCHEME="https"
    if [[ "$DRY_RUN" == false ]]; then
        # Tatsächliche Container-IP ermitteln und Service-Status prüfen
        CT_IP="$(pct exec "$CTID" -- hostname -I 2>/dev/null | awk '{print $1}' || true)"
        if pct exec "$CTID" -- systemctl is-active --quiet paperless-connector-webapp.service 2>/dev/null; then
            log "WebApp:        ${WEBAPP_SCHEME}://${CT_IP:-<Container-IP>}:8080 (Admin: $ADMIN_USER) — Service aktiv"
        else
            warn "WebApp-Service läuft NICHT! Logs: pct exec $CTID -- journalctl -u paperless-connector-webapp -n 50"
            log "WebApp:        ${WEBAPP_SCHEME}://${CT_IP:-<Container-IP>}:8080 (Admin: $ADMIN_USER)"
        fi
        log "               (erreichbar über die Container-IP, nicht die Proxmox-Host-IP)"
        [[ -n "$ALLOWED_IPS" ]] && log "               (IP-Allowlist aktiv: $ALLOWED_IPS)"
        [[ "$WEBAPP_TLS" == "yes" ]] && log "               (TLS aktiv — Zertifikat/Schlüssel unter /etc/ssl/pnc-webapp-*.pem)"
    else
        log "WebApp:        ${WEBAPP_SCHEME}://<Container-IP>:8080 (Admin: $ADMIN_USER)"
    fi
    log ""
fi
log "Sync-Service und WebApp sind aktiviert und starten automatisch mit dem Container (onboot=1)."
log ""
log "Nützliche Befehle:"
log "  Status:    pct exec $CTID -- systemctl status paperless-connector"
log "  Logs:      pct exec $CTID -- journalctl -u paperless-connector -f"
if [[ "$WEBAPP" == "yes" ]]; then
    log "  WebApp:    pct exec $CTID -- systemctl status paperless-connector-webapp"
    log "  WebApp-Logs: pct exec $CTID -- journalctl -u paperless-connector-webapp -f"
fi
log "  Shell:     pct enter $CTID"
log "  Stop:      pct stop $CTID"
log "  Destroy:   pct destroy $CTID"
log ""

if [[ "$START_CONTAINER" == false ]]; then
    warn "Container wurde gestartet (für die Einrichtung), aber der Service läuft bereits."
    warn "Falls du den Container stoppen möchtest: pct stop $CTID"
fi

log "Fertig."
