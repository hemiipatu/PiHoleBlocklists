# ❓ Frequently Asked Questions

1. [Which tier should I use?](#1-which-tier-should-i-use)
2. [Which format should I use?](#2-which-format-should-i-use)
3. [Can I use more than one tier?](#3-can-i-use-more-than-one-tier)
4. [How often are the lists updated?](#4-how-often-are-the-lists-updated)
5. [Why is a domain blocked?](#5-why-is-a-domain-blocked)
6. [Why is a domain not blocked?](#6-why-is-a-domain-not-blocked)
7. [A site I need is blocked. What now?](#7-a-site-i-need-is-blocked-what-now)
8. [What happens when a source makes a mistake?](#8-what-happens-when-a-source-makes-a-mistake)
9. [How do I build the lists myself?](#9-how-do-i-build-the-lists-myself)

## 1. Which tier should I use?

Start with **Balanced**. Choose **Basic** when nobody is around to allow a site that stops working, for example at your
parents' home. Choose **Ultimate** when you don't mind doing that now and then, or want adult sites blocked.

Basic misses more phishing sites than Balanced, because many are listed by one source only.

## 2. Which format should I use?

| Software | Format |
| :--- | :--- |
| Pi-hole | Hosts (`balanced.txt`), which the setup script uses, or Adblock |
| AdGuard Home | Adblock (`balanced-adblock.txt`) or hosts |
| Anything that wants one name on each line | Domains only (`balanced-domains.txt`) |

Hosts and domains-only files block exactly the names in them. In the Adblock files, a line such as `||example.com^` also
blocks everything under `example.com`, so they block a little more. A line without those marks blocks just that name; it
is used when the source listed only that name, because others may share the domain.

## 3. Can I use more than one tier?

There is no need: Balanced holds all of Basic, and Ultimate all of Balanced. Lists from elsewhere are fine next to them.

## 4. How often are the lists updated?

Every day. Pi-hole downloads its lists once a week; run `sudo pihole -g` to do it now.

## 5. Why is a domain blocked?

Because its score is high enough for your tier. Each maker that lists it adds its trust, and popular sites lose points.
Two examples with a well-trusted source (3) and another (2):

| Domain | Score | Lowest tier |
| :--- | :--- | :--- |
| Listed by both, hardly visited | 3 + 2 = 5 | Basic |
| Listed by both, in the top 1,000 | 3 + 2 − 2 = 3 | Basic |
| Listed by the first, in the top 1,000 | 3 − 4 = −1 | None |

The sources and their trust are in the [README](../README.md#-sources).

## 6. Why is a domain not blocked?

It may not be listed by any source, be popular with too little proof against it, or no longer exist. If it should be
blocked, report it to one of the sources, which helps everyone who uses them, or
[open an issue](https://github.com/hemiipatu/PiHoleBlocklists/issues/new/choose).

## 7. A site I need is blocked. What now?

1. Look in your blocker's query log for the domain that was blocked.
2. Allow it there.
3. [Report it](https://github.com/hemiipatu/PiHoleBlocklists/issues/new/choose) with your tier.

## 8. What happens when a source makes a mistake?

On a popular site, one source is usually not enough to block it. The release notes name any of the 10,000 most visited
sites that is newly blocked, so a mistake that does get through is noticed. Banks, public services, updates and other
essential sites are in `protected.txt` and are never blocked.

## 9. How do I build the lists myself?

With Python 3.12 or newer, and nothing else to install:

```bash
python build.py
```

The lists appear in `dist/lists/`. The first build starts an empty database, so dead domains only drop out once it has
run for more than 14 days. Keep `dist/domains.db` between builds.
