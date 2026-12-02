# 📘 Installation Guide - Pi-hole Blocklists

A step-by-step guide to install, verify, update, troubleshoot and remove PiHoleBlocklists with Pi-hole or AdGuard Home.

## 📋 Table of Contents

1. [Requirements](#️-requirements)
2. [Installation](#-installation)
3. [Verification Steps](#-verification-steps)
4. [Updating](#-updating)
5. [Troubleshooting](#-troubleshooting)
6. [Uninstallation](#️-uninstallation)
7. [Security Notes](#-security-notes)
8. [Support and Related Resources](#-support-and-related-resources)

---

## ⚙️ Requirements

### Prerequisites Checklist

- [ ] **A Pi-hole or AdGuard Home installation**, depending on the platform you want to configure
- [ ] **Internet access** from the device running the setup script
- [ ] **`curl`** and either **`sha256sum`** or **`shasum`**
- [ ] **Root privileges** to run the setup script (`sudo` on Linux)
- [ ] **For Pi-hole:** Pi-hole installed, the `pihole` command and `sqlite3` available, and `/etc/pihole/gravity.db` present
- [ ] **For AdGuard Home:** access to its web interface to add the printed blocklist URL

### What Gets Installed

The setup script retrieves the latest versioned GitHub release, downloads the selected tier and its SHA-256 manifest,
and verifies that the file matches the manifest before proceeding. It will:
- ✅ **Pi-hole:** Add the selected versioned list URL to Pi-hole, attempt to apply domains from the repository whitelist, and run `pihole -g` to rebuild Gravity
- ✅ **AdGuard Home:** Print the verified versioned list URL and instructions for adding it through the AdGuard Home web interface
- ✅ **NOT** change AdGuard Home's configuration automatically

The script requires root privileges for both platform choices.

---

## 🚀 Installation

### Step 1: Choose a Tier

| Tier | Coverage | Considerations |
| :--- | :--- | :--- |
| **Basic** | Malware, phishing, and a small set of ad sources | Lightest option |
| **Balanced** | Basic plus broader ad, fraud, and scam sources | Recommended for many home networks |
| **Ultimate** | Balanced plus additional malware, adult-content, ransomware, and redirect sources | Broadest coverage; greater false-positive risk |

For details about the tiers, source data, and generated files, see the [README.md](../README.md).

### Step 2: Run the Setup Script

#### Quick Install (Recommended)

Run this on the Pi-hole or AdGuard Home host:

```bash
curl -sSLf https://raw.githubusercontent.com/hemiipatu/piholeblocklists/master/setup.sh | sudo bash
```

#### Manual Inspect & Run (Security-Minded)

If you prefer to inspect the script before running it with root privileges:

1. **Download the setup script**
   ```bash
   curl -sSLf -o setup.sh https://raw.githubusercontent.com/hemiipatu/piholeblocklists/master/setup.sh
   ```

2. **Inspect the script** in a text editor or in the terminal:
   ```bash
   less setup.sh
   ```

3. **Run the script**
   ```bash
   sudo bash setup.sh
   ```

### Step 3: Choose the Platform and Tier

The script prompts you to select:

1. **Platform:** Pi-hole or AdGuard Home
2. **Tier:** Basic, Balanced, or Ultimate

The script reports errors if it cannot resolve a supported release tag, download the selected list or checksum
manifest, or verify the checksum.

### Step 4: Finish the Platform Setup

- **Pi-hole:** Nothing more to do; the script adds the list and rebuilds Gravity.
- **AdGuard Home:** Add the printed URL as a custom DNS blocklist in its web interface.

---

## ✅ Verification Steps

### Check 1: Pi-hole Lists the Blocklist

1. Confirm the setup script completed its Gravity rebuild without errors.
2. In the Pi-hole admin interface, open the Adlists management page and confirm the PiHoleBlocklists release URL is present and enabled.
3. To inspect the configured entries from a terminal:

   ```bash
   sudo sqlite3 /etc/pihole/gravity.db \
     "SELECT address, enabled, comment FROM adlist WHERE comment LIKE 'Custom Blocklist Tier%';"
   ```

### Check 2: AdGuard Home Uses the Blocklist

1. In the AdGuard Home web interface, confirm the verified URL printed by the setup script is added as a custom DNS blocklist.
2. Confirm the list is enabled and its update status is successful.

### Check 3: Clients Use the DNS Server

Confirm clients are using Pi-hole or AdGuard Home for DNS, and review its query log when checking whether a domain is blocked.

---

## 🔄 Updating

The installer uses versioned release URLs. Running it again resolves the current release and prompts you to select a
platform and tier, so the same steps update the lists or change the tier.

The source definitions and whitelist used to build published lists are maintained in the repository; editing local
copies does not change the already published release lists.

### Pi-hole

1. Run the setup command again and choose the desired tier.
2. The new release URL is added to Pi-hole; the previous versioned entry is not automatically removed.
3. In the Pi-hole Adlists management page, remove older PiHoleBlocklists entries or tiers you no longer want.
4. Rebuild Gravity after removing entries:

   ```bash
   sudo pihole -g
   ```

### AdGuard Home

Run the setup script again, then replace the existing custom-list URL in AdGuard Home with the new versioned URL it
prints. The script does not update the AdGuard Home configuration itself.

---

## 🐛 Troubleshooting

### Issue 1: "This script must be run with sudo"

**Cause:** The script checks for root privileges, even when selecting the AdGuard Home option.

**Solution:** Run the script with root privileges:

```bash
sudo bash setup.sh
```

---

### Issue 2: Pi-hole Gravity Database Not Found

**Cause:** The script is not running on the Pi-hole host, or Pi-hole is not installed.

**Solution:** Run the script on the Pi-hole host and confirm Pi-hole is installed and `/etc/pihole/gravity.db` exists.
The AdGuard Home option does not require this database, but the script still requires root privileges.

---

### Issue 3: A Required Command Is Missing

**Solution:** Confirm `curl` and a SHA-256 utility (`sha256sum` or `shasum`) are available. Pi-hole mode also requires
`sqlite3` and the `pihole` command.

---

### Issue 4: Latest Release Cannot Be Found or Has an Invalid Tag

**Solution:** Check internet access to GitHub and confirm the project has a versioned release. The installer expects a
version tag in the `vX.Y.Z` format.

---

### Issue 5: Checksum Verification Fails

**Solution:** Do not continue with a file that fails verification. Retry later and check the project's
[releases](https://github.com/hemiipatu/PiHoleBlocklists/releases) for a valid tier file and checksum manifest.

---

### Issue 6: AdGuard Home Is Not Using the Selected List

**Cause:** The script only prints a URL for AdGuard Home.

**Solution:** Add that URL as a custom DNS blocklist in its web interface, enable the list, and refresh its status.

---

### Issue 7: A Domain Is Still Accessible or a Site Is Not Working

**Solutions:**
1. Confirm the intended tier is enabled and the DNS service has refreshed its lists
2. Confirm affected clients use the Pi-hole or AdGuard Home server
3. Review the query log and consider whether a different tier or an allowlist exception is appropriate

More problems and answers: [README Troubleshooting](../README.md#-troubleshooting).

---

## 🗑️ Uninstallation

### Pi-hole

1. Open the Pi-hole Adlists management page.
2. Remove only the PiHoleBlocklists versioned URL entries you want to uninstall; leave other lists intact.
3. Rebuild Gravity:

   ```bash
   sudo pihole -g
   ```

The setup script may also add repository whitelist domains with the comment `Auto-added via Repository Setup`. Removing
the blocklist does not remove these allowlist entries. Review them separately and remove only entries you have
confirmed are no longer needed.

### AdGuard Home

Remove the PiHoleBlocklists custom DNS blocklist from the AdGuard Home web interface.

---

## 🔒 Security Notes

- **Root script:** The quick-install command runs a remotely downloaded script with root privileges. Review the script first if you want to inspect it before execution.
- **Checksums:** The installer checks the downloaded blocklist against a SHA-256 manifest. This detects a mismatch but does not prove the manifest's publisher identity; the manifest is not signed.
- **Pi-hole changes:** Pi-hole mode writes a list entry to the Pi-hole database, may add whitelist entries, and rebuilds Gravity.
- **False positives:** Review the protection tiers and monitor for false positives after installation.

To report a vulnerability privately, see the [Security Policy](../SECURITY.md).

---

## 📚 Support and Related Resources

If you encounter issues not covered here:

1. **Check the main [README.md](../README.md)** for project details and tier descriptions
2. **Search GitHub issues:** https://github.com/hemiipatu/PiHoleBlocklists/issues
3. **Create a new issue:** https://github.com/hemiipatu/PiHoleBlocklists/issues/new/choose with:
   - Platform and selected tier
   - Affected domains
   - Relevant error output
   - Steps to reproduce the issue

- [Pi-hole Documentation](https://docs.pi-hole.net/)
- [AdGuard Home Documentation](https://github.com/AdguardTeam/AdGuardHome/wiki)
- [Project Releases](https://github.com/hemiipatu/PiHoleBlocklists/releases)

---

**Last Updated:** December 2026
