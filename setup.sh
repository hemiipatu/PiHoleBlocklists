#!/usr/bin/env bash
# Adds a blocklist tier to Pi-hole, or prints its URL for AdGuard Home. The URL always leads to the newest release.
# Run with Bash and sudo. Pi-hole mode also requires curl, sqlite3, and pihole.

set -euo pipefail

TEMP_BLOCKLIST=""
TEMP_CHECKSUMS=""
TEMP_WHITELIST=""

# Remove temporary downloads on both successful completion and early exit.
cleanup() {
  [ -z "$TEMP_BLOCKLIST" ] || rm -f -- "$TEMP_BLOCKLIST"
  [ -z "$TEMP_CHECKSUMS" ] || rm -f -- "$TEMP_CHECKSUMS"
  [ -z "$TEMP_WHITELIST" ] || rm -f -- "$TEMP_WHITELIST"
}

trap cleanup EXIT

# Questions are read from the terminal, because "curl ... | sudo bash" has the script itself as input.
ask() {
  if [ -t 0 ]; then
    read -r -p "$1" REPLY
  elif { exec 3</dev/tty; } 2>/dev/null; then
    read -r -p "$1" REPLY <&3
  elif ! read -r REPLY; then
    echo "[!] Error: No terminal to ask on. Download setup.sh and run it with: sudo bash setup.sh"
    exit 1
  fi
}

# Makes BLOCKLIST_URL this project's only tier in Pi-hole. Entries from earlier runs, for a release or another tier, are
# removed, because each tier already holds the smaller ones. Lists from elsewhere and the category lists stay.
register_list() {
  local release="https://github.com/${GITHUB_USER}/${REPO_NAME}/releases/%"
  local branch="https://raw.githubusercontent.com/${GITHUB_USER}/${REPO_NAME}/%/blocklists"
  local removed
  # A new entry rather than a changed one: Pi-hole keeps downloads by entry, so a changed one could go on using the old
  # list. It takes over the groups of the entries it replaces.
  removed=$(sqlite3 -cmd ".timeout 30000" "$GRAVITY_DB" "
    BEGIN IMMEDIATE;
    CREATE TEMP TABLE earlier AS SELECT id, address FROM adlist WHERE address <> '$BLOCKLIST_URL' AND (
      address LIKE '$release/basic.txt' OR address LIKE '$release/balanced.txt' OR address LIKE '$release/ultimate.txt' OR
      address LIKE '$branch/basic.txt' OR address LIKE '$branch/balanced.txt' OR address LIKE '$branch/ultimate.txt');
    CREATE TEMP TABLE added AS SELECT 1 WHERE NOT EXISTS (SELECT 1 FROM adlist WHERE address = '$BLOCKLIST_URL');
    INSERT INTO adlist (address, comment) SELECT '$BLOCKLIST_URL', '$COMMENT' FROM added;
    UPDATE adlist SET enabled = 1 WHERE address = '$BLOCKLIST_URL';
    DELETE FROM adlist_by_group WHERE EXISTS (SELECT 1 FROM added)
      AND adlist_id = (SELECT id FROM adlist WHERE address = '$BLOCKLIST_URL')
      AND EXISTS (SELECT 1 FROM adlist_by_group WHERE adlist_id IN (SELECT id FROM earlier));
    INSERT OR IGNORE INTO adlist_by_group (adlist_id, group_id)
      SELECT (SELECT id FROM adlist WHERE address = '$BLOCKLIST_URL'), group_id
      FROM adlist_by_group WHERE adlist_id IN (SELECT id FROM earlier);
    DELETE FROM adlist WHERE id IN (SELECT id FROM earlier);
    SELECT '    ' || address FROM earlier;
    COMMIT;")
  if [ -n "$removed" ]; then
    echo "[+] Replaced this project's earlier entries:"
    echo "$removed"
  fi
}

main() {
  GITHUB_USER="hemiipatu"
  REPO_NAME="piholeblocklists"

  GRAVITY_DB="/etc/pihole/gravity.db"

  if [ "$EUID" -ne 0 ]; then
    echo "[!] Error: This script must be run with sudo."
    exit 1
  fi

  echo "=================================================================="
  echo "         Select DNS Blocker Platform for Blocklist Install        "
  echo "=================================================================="
  echo " 1) Pi-hole"
  echo " 2) AdGuard Home"
  echo "=================================================================="
  ask "Enter platform choice [1-2]: "
  PLATFORM_CHOICE="$REPLY"

  case "$PLATFORM_CHOICE" in
    1|2) ;;
    *) echo "[!] Invalid selection. Exiting."; exit 1 ;;
  esac

  echo ""
  echo "=================================================================="
  echo "          Select Blocklist Protection Tier                       "
  echo "=================================================================="
  echo " 1) Basic    - Only what is safe to block: proven ads, malware & phishing"
  echo " 2) Balanced - Recommended for home networks (More ads, malware, phishing & scams)"
  echo " 3) Ultimate - Maximum protection (Everything listed, and adult sites)"
  echo "=================================================================="
  ask "Enter tier choice [1-3]: "
  TIER_CHOICE="$REPLY"

  case $TIER_CHOICE in
    1) FILE="basic.txt" ;;
    2) FILE="balanced.txt" ;;
    3) FILE="ultimate.txt" ;;
    *) echo "[!] Invalid selection. Exiting."; exit 1 ;;
  esac

  # Resolve the latest release once, so the list and the checksums checked below come from the same one.
  RELEASES_API_URL="https://api.github.com/repos/${GITHUB_USER}/${REPO_NAME}/releases/latest"
  if ! RELEASE_TAG=$(curl -sSLf -H "Accept: application/vnd.github+json" "$RELEASES_API_URL" | sed -n 's/^[[:space:]]*"tag_name":[[:space:]]*"\([^"]*\)".*/\1/p' | head -n 1); then
    echo "[!] Error: Failed to determine the latest blocklist release."
    exit 1
  fi

  if [[ ! "$RELEASE_TAG" =~ ^v[0-9]+(\.[0-9]+){2}$ ]]; then
    echo "[!] Error: Latest release returned an invalid version tag."
    exit 1
  fi

  RELEASE_BASE_URL="https://github.com/${GITHUB_USER}/${REPO_NAME}/releases/download/${RELEASE_TAG}"
  DOWNLOAD_URL="${RELEASE_BASE_URL}/${FILE}"
  # What Pi-hole and AdGuard Home download from then on: GitHub leads this to the newest release's file, so the daily
  # lists reach them without running this script again
  BLOCKLIST_URL="https://github.com/${GITHUB_USER}/${REPO_NAME}/releases/latest/download/${FILE}"
  CHECKSUM_URL="${RELEASE_BASE_URL}/sha256sums.txt"
  WHITELIST_URL="https://raw.githubusercontent.com/${GITHUB_USER}/${REPO_NAME}/main/whitelist.txt"

  # --- SHA256 INTEGRITY VERIFICATION ---
  # This detects mismatches against the release manifest; it is not a signed publisher identity check.
  echo ""
  echo "[+] Fetching blocklist release assets and checksum manifest..."
  TEMP_BLOCKLIST=$(mktemp)
  TEMP_CHECKSUMS=$(mktemp)

  if ! curl -sSLf "$DOWNLOAD_URL" -o "$TEMP_BLOCKLIST"; then
    echo "[!] Error: Failed to download blocklist asset: ${FILE}"
    exit 1
  fi

  if ! curl -sSLf "$CHECKSUM_URL" -o "$TEMP_CHECKSUMS"; then
    echo "[!] Error: Failed to download checksum manifest. Refusing to continue."
    exit 1
  fi

  EXPECTED_HASH=$(awk -v file="$FILE" '$2 == file { print $1 }' "$TEMP_CHECKSUMS")
  if [[ ! "$EXPECTED_HASH" =~ ^[[:xdigit:]]{64}$ ]]; then
    echo "[!] Error: Checksum manifest has no valid SHA256 entry for ${FILE}."
    exit 1
  fi

  echo "[+] Verifying SHA256 checksum for ${FILE}..."
  if command -v sha256sum >/dev/null 2>&1; then
    ACTUAL_HASH=$(sha256sum "$TEMP_BLOCKLIST" | awk '{print $1}')
  elif command -v shasum >/dev/null 2>&1; then
    ACTUAL_HASH=$(shasum -a 256 "$TEMP_BLOCKLIST" | awk '{print $1}')
  else
    echo "[!] Error: No SHA256 utility found on system. Refusing to continue."
    exit 1
  fi

  if [ "$EXPECTED_HASH" != "$ACTUAL_HASH" ]; then
    echo "[!] FATAL SECURITY ERROR: Checksum mismatch for ${FILE}!"
    echo "    Expected: ${EXPECTED_HASH}"
    echo "    Got:      ${ACTUAL_HASH}"
    exit 1
  fi
  echo "    ✔ Checksum Verified: Integrity OK (${ACTUAL_HASH:0:12}...)"

  # --- PLATFORM REGISTRATION ---
  if [ "$PLATFORM_CHOICE" -eq 1 ]; then
    # --- PI-HOLE INSTALLATION ---
    if [ ! -f "$GRAVITY_DB" ]; then
      echo "[!] Error: Pi-hole gravity database not found at $GRAVITY_DB."
      exit 1
    fi

    echo ""
    echo "[+] Adding ${FILE} blocklist tier to Pi-hole..."
    COMMENT="Custom Blocklist Tier (${FILE})"
    register_list

    echo "[+] Fetching repository whitelist from GitHub..."
    TEMP_WHITELIST=$(mktemp)
    if curl -sSL -f "$WHITELIST_URL" -o "$TEMP_WHITELIST"; then
      DOMAINS_TO_ADD=""
      while IFS= read -r line || [ -n "$line" ]; do
        domain=$(echo "$line" | sed -e 's/#.*//' -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' | tr '[:upper:]' '[:lower:]')
        if [ -n "$domain" ]; then
          DOMAINS_TO_ADD="$DOMAINS_TO_ADD $domain"
        fi
      done < "$TEMP_WHITELIST"

      if [ -n "$DOMAINS_TO_ADD" ]; then
        echo "[+] Applying whitelist entries via Pi-hole CLI..."
        # Pi-hole 6 renamed "pihole whitelist" to "pihole allow"
        ALLOW_COMMAND="whitelist"
        if [[ "$(pihole --help)" == *allowlist* ]]; then
          ALLOW_COMMAND="allow"
        fi
        if ! echo "$DOMAINS_TO_ADD" | xargs -n 50 pihole "$ALLOW_COMMAND" --comment "Auto-added via Repository Setup" > /dev/null; then
          echo "[!] Warning: Some whitelist entries could not be added. Continuing."
        fi
      fi
    fi
    echo "[+] Rebuilding Pi-hole Gravity database..."
    pihole -g

  else
    # --- ADGUARD HOME INSTALLATION ---
    # AdGuard Home is configured manually; this mode only prints the URL.
    echo ""
    echo "[+] Blocklist URL for AdGuard Home (always the newest release):"
    echo "    Blocklist URL: $BLOCKLIST_URL"
    echo ""
    echo "To add this in AdGuard Home:"
    echo " 1. Open AdGuard Home Web UI"
    echo " 2. Go to Filters -> DNS blocklists -> Add blocklist -> Add a custom list"
    echo " 3. Name: PiHoleBlocklists (${FILE})"
    echo " 4. URL: $BLOCKLIST_URL"
    echo " 5. Remove any PiHoleBlocklists list you added before"
  fi

  echo ""
  echo "=================================================================="
  echo " Setup Complete! Network protection successfully updated.         "
  echo "=================================================================="
}

main "$@"
