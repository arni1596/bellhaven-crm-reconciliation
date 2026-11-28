"""Scrape every Bellhaven community, including the homepage-only facility."""

from __future__ import annotations

import re
from collections.abc import Callable
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from .config import SITE_BASE
from .models import Facility

Fetch = Callable[[str], str]
_CITY_LINE = re.compile(
    r"^(?P<city>.+),\s*(?P<state>[A-Z]{2})\s+(?P<zip>\d{5}(?:-\d{4})?)$"
)
_COUNT = re.compile(r"(\d+)\s+communities", re.I)


class ScrapeError(RuntimeError):
    pass


def parse_listing(html: str) -> tuple[list[str], str | None, int | None]:
    soup = BeautifulSoup(html, "html.parser")
    slugs = []
    for anchor in soup.select(".card h3 a[href]"):
        href = anchor["href"].split("#")[0]
        if href.startswith("/communities/") and "?" not in href:
            slugs.append(href)
    nxt = None
    for anchor in soup.select(".pager a[href]"):
        if "Next" in anchor.get_text(" ", strip=True):
            nxt = anchor["href"]
    listed = None
    match = re.search(r"(\d+)\s+communities listed", soup.get_text(" "), re.I)
    if match:
        listed = int(match.group(1))
    return slugs, nxt, listed


def parse_community_links(html: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    found = []
    for anchor in soup.select("a[href]"):
        href = anchor["href"].split("#")[0]
        if href.startswith("/communities/") and "?" not in href and href not in found:
            found.append(href)
    return found


def parse_homepage_count(html: str) -> int | None:
    soup = BeautifulSoup(html, "html.parser")
    match = _COUNT.search(soup.get_text(" "))
    return int(match.group(1)) if match else None


def parse_detail(html: str, slug: str, base: str, in_directory: bool) -> Facility:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.select_one(".wrap h1") or soup.select_one("h1")
    if title is None:
        raise ScrapeError(f"{slug}: detail page has no facility name")
    fields = {}
    for term in soup.select("dl.detail dt"):
        value = term.find_next_sibling("dd")
        fields[term.get_text(strip=True).lower()] = value
    address = fields.get("address")
    if address is None:
        raise ScrapeError(f"{slug}: detail page has no address")
    lines = list(address.stripped_strings)
    if len(lines) < 2:
        raise ScrapeError(f"{slug}: address is incomplete: {lines!r}")
    match = _CITY_LINE.match(lines[-1])
    if not match:
        raise ScrapeError(f"{slug}: cannot parse city/state/ZIP from {lines[-1]!r}")
    offerings_node = fields.get("care offerings")
    offerings = (
        tuple(badge.get_text(strip=True) for badge in offerings_node.select(".badge"))
        if offerings_node is not None
        else ()
    )
    phone = fields["phone"].get_text(strip=True) if "phone" in fields else ""
    admin = fields["administrator"].get_text(strip=True) if "administrator" in fields else ""
    return Facility(
        slug=slug,
        url=urljoin(base.rstrip("/") + "/", slug.lstrip("/")),
        name=title.get_text(strip=True),
        street=", ".join(lines[:-1]),
        city=match.group("city").strip(),
        state=match.group("state"),
        zip=match.group("zip"),
        care_offerings=offerings,
        phone=phone,
        administrator=admin,
        in_directory=in_directory,
    )


def scrape(fetch: Fetch, base: str = SITE_BASE) -> list[Facility]:
    home = fetch("/")
    expected = parse_homepage_count(home)
    directory: list[str] = []
    seen_pages: set[str] = set()
    path: str | None = "/communities"
    claimed = None
    while path and path not in seen_pages:
        seen_pages.add(path)
        slugs, path, count = parse_listing(fetch(path))
        if claimed is None:
            claimed = count
        elif count is not None and count != claimed:
            raise ScrapeError(
                f"directory count changed from {claimed} to {count}; the listing may have changed mid-scrape"
            )
        for slug in slugs:
            if slug not in directory:
                directory.append(slug)
    if claimed is None:
        raise ScrapeError("directory page no longer says how many communities are listed")
    if len(directory) != claimed:
        raise ScrapeError(
            f"directory says {claimed} communities but {len(directory)} unique listings were collected"
        )
    extras = [slug for slug in parse_community_links(home) if slug not in directory]
    about_links = parse_community_links(fetch("/about"))
    for slug in about_links:
        if slug not in directory and slug not in extras:
            extras.append(slug)
    facilities = [parse_detail(fetch(slug), slug, base, True) for slug in directory]
    facilities.extend(parse_detail(fetch(slug), slug, base, False) for slug in extras)
    if expected is not None and len(facilities) != expected:
        raise ScrapeError(
            f"homepage says {expected} communities but {len(facilities)} facility pages were parsed"
        )
    slugs = [item.slug for item in facilities]
    if len(slugs) != len(set(slugs)):
        raise ScrapeError("scrape produced duplicate facility slugs")
    return facilities


def live_fetch(base: str = SITE_BASE, delay: float = 0.05) -> Fetch:
    session = requests.Session()
    session.headers["User-Agent"] = "bellhaven-recon/1.0"

    def fetch(path: str) -> str:
        url = base.rstrip("/") + path if path.startswith("/") else urljoin(base.rstrip("/") + "/", path)
        response = session.get(url, timeout=30, allow_redirects=False)
        if response.status_code >= 300:
            raise ScrapeError(f"GET {path} returned HTTP {response.status_code}")
        response.raise_for_status()
        if delay:
            import time

            time.sleep(delay)
        return response.text

    return fetch


def scrape_live(base: str = SITE_BASE) -> list[Facility]:
    return scrape(live_fetch(base), base)
