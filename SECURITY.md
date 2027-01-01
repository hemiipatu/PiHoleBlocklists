# Security Policy

## 🛡️ Supported Versions

Only the latest release of Pi-hole Blocklists receives security fixes. Please update to it before reporting a problem.

| Version | Supported |
|---------|-----------|
| Latest release | ✅ |
| Older releases | ❌ |

## 📣 Reporting a Vulnerability

**Please do not report security problems in public issues, discussions or pull requests.**

Report them privately through GitHub instead:

1. Go to the [Security tab](https://github.com/hemiipatu/PiHoleBlocklists/security) of this repository
2. Choose **Report a vulnerability** ([direct link](https://github.com/hemiipatu/PiHoleBlocklists/security/advisories/new))
3. Describe the problem, the affected version, and the steps to reproduce it

Only the maintainer can see the report. You will get a reply as soon as possible, and you will be kept informed while a fix is prepared. Once a fix is released, the advisory is published and you are credited unless you ask not to be.

## 🔒 Scope

Please report anything that lets someone:
- Get a harmful or misleading entry into the published lists, or remove a protective one, without review
- Tamper with a release so the setup script accepts lists that fail their SHA-256 checksums
- Run code through the build, setup or update scripts

Not in scope: false positives and missed domains (open a normal issue instead), and problems in Pi-hole itself or in the upstream sources.
