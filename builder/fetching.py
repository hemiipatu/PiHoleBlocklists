"""Downloads the sources and the ranking of the most visited sites."""
import http.client
import io
import time
import urllib.request
import zipfile

from .names import extract_domains

RANKING_URL = "https://tranco-list.eu/top-1m.csv.zip"  # the most visited sites, as "rank,domain" lines
TIMEOUT = 60
RETRY_WAITS = (5, 20)  # seconds before the second and third attempts


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (BlocklistCompiler/7.0)"})
    for wait in (*RETRY_WAITS, None):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                return response.read()
        except (http.client.HTTPException, OSError) as e:
            if wait is None:
                raise
            print(f"{url}: {e}; trying again in {wait} seconds")
            time.sleep(wait)
    raise AssertionError("unreachable")


def fetch_source(url: str) -> set[str] | None:
    """A source's domains, or None when it can't be downloaded."""
    try:
        text = fetch(url).decode("utf-8", "ignore")
    except (http.client.HTTPException, OSError):
        return None
    return {name for line in text.splitlines() for name in extract_domains(line)}


def fetch_ranking() -> dict[str, int] | None:
    """The rank of the million most visited sites, or None when it can't be read."""
    try:
        with zipfile.ZipFile(io.BytesIO(fetch(RANKING_URL))) as archive:
            lines = archive.read("top-1m.csv").decode().splitlines()
        return {domain: int(rank) for rank, domain in (line.split(",") for line in lines)}
    except (http.client.HTTPException, OSError, zipfile.BadZipFile, KeyError, ValueError):
        return None
