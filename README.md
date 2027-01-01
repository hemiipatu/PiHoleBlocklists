# PiHoleBlocklists

> Stop ads, tracking and other virtual garbage.

[![License: GPL v3](https://img.shields.io/badge/license-gplv3-blue.svg?style=for-the-badge)](https://www.gnu.org/licenses/gpl-3.0)
[![CI](https://img.shields.io/github/actions/workflow/status/hemiipatu/PiHoleBlocklists/ci.yml?branch=main&label=ci&style=for-the-badge)](https://github.com/hemiipatu/PiHoleBlocklists/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/hemiipatu/PiHoleBlocklists?style=for-the-badge)](https://github.com/hemiipatu/PiHoleBlocklists/releases/latest)
![GitHub issues](https://img.shields.io/github/issues/hemiipatu/PiHoleBlocklists?style=for-the-badge)

## 📋 Overview

Blocklists for Pi-hole, AdGuard Home and other DNS blockers, in three tiers. They are built from well-known sources, but
not simply merged: every domain is rated by who lists it and how popular it is, and has to earn its place in a tier.

- **Rated, not copied:** one source's mistake on a popular site is not enough to block it
- **Dead domains removed:** every domain is looked up about once a week, and left out once it has been gone for 14 days
- **Updated every day**, with SHA-256 checksums

## 📦 The Lists

| Tier | Blocks | For |
| :--- | :--- | :--- |
| **Basic** | Ads, trackers, malware and phishing that are well proven | Networks where nothing may break |
| **Balanced** (recommended) | Basic, and domains that one good source lists | Most homes |
| **Ultimate** | Balanced, adult sites, and everything else that is listed | People who can allow a site themselves |

Each tier includes the ones above it, so one is enough.

| Tier | Pi-hole and hosts files | Adblock | Domains only |
| :--- | :--- | :--- | :--- |
| **Basic** | [basic.txt](https://github.com/hemiipatu/PiHoleBlocklists/releases/latest/download/basic.txt) | [basic-adblock.txt](https://github.com/hemiipatu/PiHoleBlocklists/releases/latest/download/basic-adblock.txt) | [basic-domains.txt](https://github.com/hemiipatu/PiHoleBlocklists/releases/latest/download/basic-domains.txt) |
| **Balanced** | [balanced.txt](https://github.com/hemiipatu/PiHoleBlocklists/releases/latest/download/balanced.txt) | [balanced-adblock.txt](https://github.com/hemiipatu/PiHoleBlocklists/releases/latest/download/balanced-adblock.txt) | [balanced-domains.txt](https://github.com/hemiipatu/PiHoleBlocklists/releases/latest/download/balanced-domains.txt) |
| **Ultimate** | [ultimate.txt](https://github.com/hemiipatu/PiHoleBlocklists/releases/latest/download/ultimate.txt) | [ultimate-adblock.txt](https://github.com/hemiipatu/PiHoleBlocklists/releases/latest/download/ultimate-adblock.txt) | [ultimate-domains.txt](https://github.com/hemiipatu/PiHoleBlocklists/releases/latest/download/ultimate-domains.txt) |

These addresses always lead to the newest release. Not sure which to use? See the [FAQ](docs/FAQ.md).

## 🚀 Quick Start

On the computer that runs Pi-hole or AdGuard Home:

```bash
curl -sSLf https://raw.githubusercontent.com/hemiipatu/PiHoleBlocklists/main/setup.sh | sudo bash
```

It asks for the platform and the tier. For Pi-hole it adds the list; for AdGuard Home it prints the address to add. To
read the script first, or to add a list by hand, see the [Installation Guide](docs/INSTALLATION_GUIDE.md).

## 🏗️ How the Lists Are Made

```text
Sources ──► Database of every domain ──► Rating ──► Dead domains out ──► Three tiers in three formats
```

1. **Collect:** every source goes into one database, which remembers who lists each domain.
2. **Rate:** each source has a trust from 1 to 4, and a domain scores the trust of the makers that list it. Two lists from
   the same maker count once.
3. **Weigh the risk:** the more visited a site is, the more it loses: from 1 point in the top million to 4 in the top
   thousand, or half of that, rounded down, when makers agree. The ranking is [Tranco](https://tranco-list.eu/)'s.
4. **Place:** 3 points make Basic, 2 Balanced and 0 Ultimate. Adult sites only go in Ultimate, however popular.
5. **Check:** a domain that DNS servers say is gone, and still is 14 days later, is left out until it is back.
6. **Correct by hand:** `protected.txt`, `whitelist.txt` and `tiers.txt` overrule the rating.

The method follows the one [HaGeZi describes](https://github.com/hagezi/dns-blocklists/blob/main/FAQ.md#sources) for
their lists. They also review domains by hand; these lists rely on rules and on reports.

When a source can't be downloaded, or suddenly halves or doubles, its entries from before are used for 7 days. The
release notes name every problem, and any of the 10,000 most visited sites that is newly blocked.

## 🙏 Sources

| Source | For | Trust |
| :--- | :--- | :--- |
| [HaGeZi](https://github.com/hagezi/dns-blocklists) Light | Ads and trackers | 4 |
| [AdAway](https://adaway.org) | Ads | 3 |
| [Peter Lowe](https://pgl.yoyo.org/adservers/) | Ads and trackers | 3 |
| [HaGeZi](https://github.com/hagezi/dns-blocklists) Threat Intelligence Feeds | Malware | 3 (Mini), 2 (Medium), 1 (full) |
| [HaGeZi](https://github.com/hagezi/dns-blocklists) Fake | Fake shops and scams | 2 |
| [OISD](https://oisd.nl/) | Ads, trackers and malware | 2 |
| [Phishing Database](https://github.com/Phishing-Database/Phishing.Database) | Phishing | 2 |
| [DurableNapkin](https://github.com/durablenapkin/scamblocklist) | Scams | 2 |
| [HaGeZi](https://github.com/hagezi/dns-blocklists) NSFW | Adult sites | 2 |
| [StevenBlack](https://github.com/StevenBlack/hosts) | Ads and adult sites | 1 |
| [Spam404](https://github.com/Spam404/lists) | Scams | 1 |

All credit for finding these domains goes to them. To change a credit, please
[open an issue](https://github.com/hemiipatu/PiHoleBlocklists/issues/new/choose).

## 🐛 Troubleshooting

- **A site doesn't work:** allow it in Pi-hole or AdGuard Home, and
  [report it](https://github.com/hemiipatu/PiHoleBlocklists/issues/new/choose) so it can be fixed for everyone.
- **The list doesn't update:** if its address has a version number, such as `/v1.0.155/`, an older setup script added it.
  Run the setup script again.
- **Anything else:** see the [Installation Guide](docs/INSTALLATION_GUIDE.md#-troubleshooting).

## 📚 File Reference

| File | Purpose |
| :--- | :--- |
| `sources.json` | The sources, with their maker, category and trust |
| `protected.txt` | Well-known sites that are never blocked |
| `whitelist.txt` | Other sites that were blocked by mistake; the setup script also allows them on the Pi-hole |
| `tiers.txt` | Domains whose tier is set by hand |
| `build.py`, `builder/` | The build |
| `setup.sh` | Adds a list to Pi-hole or AdGuard Home |
| `.github/scripts/` | Publishing, used by the daily workflow |

The `master` branch is not for changes: it holds the newest lists, for projects that download them from there.

## 🔒 Security

The setup script checks the list against the release's SHA-256 checksums. Pi-hole and AdGuard Home download later updates
over HTTPS without that check. To report a vulnerability privately, see the [Security Policy](SECURITY.md).

## 🤝 Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## 📄 License

[GNU General Public License v3.0](LICENSE)
