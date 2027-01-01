"""Decides which tier a domain belongs in, from who lists it and how much blocking it could break."""

TIERS = ("basic", "balanced", "ultimate")  # lowest first; each one includes those before it
MINIMUM_SCORES = {"basic": 3, "balanced": 2, "ultimate": 0}
RISK_BY_RANK = ((1_000, 4), (10_000, 3), (100_000, 2), (1_000_000, 1))


def trust_by_maker(listings) -> dict[str, int]:
    """
    The trust in each maker that lists a domain. listings: (maker, trust) pairs. A maker counts once,
    with its most trusted list, because its lists are not independent of each other.
    """
    best = {}
    for maker, trust in listings:
        best[maker] = max(trust, best.get(maker, 0))
    return best


def risk(rank: int | None) -> int:
    """How much could break: the more visited a domain is, the more proof it takes to block it."""
    if rank is not None:
        for limit, points in RISK_BY_RANK:
            if rank <= limit:
                return points
    return 0


def rate(listings, rank: int | None, adult_only: bool) -> str | None:
    """
    The lowest tier that blocks the domain, or None when there isn't enough proof for any. Adult sites are
    blocked on purpose, so a popular one is not a likely mistake; they only go in the highest tier.
    """
    makers = trust_by_maker(listings)
    points = 0 if adult_only else risk(rank)
    if len(makers) > 1:  # makers that agree are rarely all wrong, and big trackers are popular too
        points //= 2
    score = sum(makers.values()) - points
    for tier in TIERS:
        if score >= MINIMUM_SCORES[tier] and (tier == "ultimate" or not adult_only):
            return tier
    return None
