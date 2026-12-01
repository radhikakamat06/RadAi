"""Bounded public-site audit with fixture and short-lived cache support."""

import asyncio
from collections import OrderedDict
from ipaddress import ip_address
import re
import socket
from time import monotonic
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx
from bs4 import BeautifulSoup

from .fixtures import CATEGORIES, PERSONAS, POLICIES

PAGE_PATHS = {
    "About": ("about", "about-us"),
    "Privacy": ("privacy", "privacy-policy"),
    "Terms": ("terms", "terms-of-service"),
    "Refund / Cancellation": ("refund-policy", "returns", "cancellation-policy"),
    "Contact": ("contact", "contact-us"),
    "Catalog": ("shop", "products", "collections"),
}
CATALOG_PATTERNS = {
    "5943": r"\b(notebooks?|journals?|planners?|stationery|pens)\b",
    "5651": r"\b(shirts?|hoodies?|jeans|apparel|dresses)\b",
    "5732": r"\b(headphones|laptops?|cameras?|tablets?|smartphones?)\b",
}
RESTRICTED = re.compile(r"\b(vape cartridges?|nicotine pods?|disposable vapes?|unlicensed gambling|counterfeit goods)\b", re.I)
BLOCKED = re.compile(r"just a moment|access denied|verify you are human|captcha", re.I)
CACHE = OrderedDict()


def website_url(value):
    parts = urlsplit(value)
    if (
        parts.scheme not in {"http", "https"} or not parts.hostname
        or parts.username is not None or parts.password is not None
        or parts.port not in {None, 443 if parts.scheme == "https" else 80}
        or not re.fullmatch(r"[a-z0-9.-]+", parts.hostname, re.I)
    ):
        raise ValueError("Enter a public HTTP or HTTPS website URL using its standard port.")
    return urlunsplit((parts.scheme, parts.hostname, parts.path or "/", parts.query, ""))


async def public_address(url):
    parts = urlsplit(url)
    port = 443 if parts.scheme == "https" else 80
    addresses = await asyncio.get_running_loop().getaddrinfo(
        parts.hostname, port, type=socket.SOCK_STREAM
    )
    ips = [ip_address(entry[4][0]) for entry in addresses]
    if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
        raise ValueError("The site does not resolve exclusively to public addresses.")
    return next((ip for ip in ips if ip.version == 4), ips[0])


async def fetch_page(client, url, ip):
    parts = urlsplit(url)
    address = f"[{ip}]" if ip.version == 6 else str(ip)
    pinned_url = urlunsplit(parts._replace(netloc=address))
    try:
        async with client.stream(
            "GET", pinned_url, headers={"Host": parts.hostname},
            extensions={"sni_hostname": parts.hostname},
        ) as response:
            if response.status_code != 200 or "html" not in response.headers.get("content-type", "").lower():
                return None
            body = bytearray()
            async for chunk in response.aiter_bytes(chunk_size=16384):
                body.extend(chunk)
                if len(body) > 384_000:
                    return None
    except httpx.HTTPError:
        return None
    soup = BeautifulSoup(bytes(body), "html.parser")
    links = [urljoin(url, anchor["href"]) for anchor in soup.find_all("a", href=True, limit=400)]
    for tag in soup(["script", "style", "noscript", "header", "footer", "nav"]):
        tag.decompose()
    text = " ".join(soup.stripped_strings)[:12000]
    if len(text) < 30 or BLOCKED.search(text[:500]):
        return None
    return text, links


async def scrape(url):
    ip = await asyncio.wait_for(public_address(url), timeout=2)
    origin = urljoin(url, "/")
    async with httpx.AsyncClient(timeout=2.5, trust_env=False, follow_redirects=False) as client:
        home = await fetch_page(client, url, ip)
        if not home:
            return {}
        pages = {"Home": (home[0], url)}

        async def scan(label, paths):
            discovered = []
            for link in home[1]:
                try:
                    same_origin = website_url(link).startswith(origin)
                except ValueError:
                    continue
                if same_origin and any(path in urlsplit(link).path.lower() for path in paths):
                    discovered.append(website_url(link))
            candidates = dict.fromkeys(discovered[:2] + [urljoin(origin, path) for path in paths[:2]])
            for candidate in candidates:
                page = await fetch_page(client, candidate, ip)
                if page and (label in {"About", "Catalog"} or policy_present(label, page[0])):
                    pages[label] = (page[0], candidate)
                    return

        await asyncio.gather(*(scan(label, paths) for label, paths in PAGE_PATHS.items()))
    return pages


def policy_present(label, body):
    patterns = {
        "Privacy": r"\b(privacy|personal data|personal information)\b",
        "Terms": r"\b(terms|conditions|agreement)\b",
        "Refund / Cancellation": r"\b(refunds?|returns?|cancellations?)\b",
        "Contact": r"\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b|\+?\d[\d ()-]{7,}\d",
    }
    return len(body) >= 65 and bool(re.search(patterns[label], body, re.I))


async def audit(url, declared):
    await asyncio.sleep(0.85)
    fixture = next((item for item in PERSONAS.values() if url == item["website"] + "/"), None)
    source = "Local website fixture"
    if fixture:
        pages = {
            "Home": (fixture["catalog"], url),
            "About": (fixture["business"], url + "about"),
            "Catalog": (fixture["catalog"], url + "shop"),
            **{label: (body, url + PAGE_PATHS[label][0]) for label, body in POLICIES.items()},
        }
        if fixture is PERSONAS["amber"]:
            pages.pop("Refund / Cancellation")
    else:
        source = "Live website"
        cached = CACHE.get(url)
        if cached and monotonic() - cached[0] < 300:
            source, pages = "Cached live website", cached[1]
        else:
            try:
                pages = await asyncio.wait_for(scrape(url), timeout=8)
            except (OSError, ValueError, TimeoutError, httpx.HTTPError):
                pages = {}
            if pages:
                CACHE[url] = monotonic(), pages
                CACHE.move_to_end(url)
                if len(CACHE) > 32:
                    CACHE.popitem(last=False)
    if not pages:
        return {
            "status": "review", "summary": "Website evidence unavailable",
            "evidence": [url], "actions": ["Confirm the public website URL or supply links to the catalog and policies."],
            "source": source,
        }

    evidence = [f"{name} · {address}" for name, (_, address) in pages.items()]
    actions = []
    missing = [label for label in POLICIES if label not in pages]
    for label in missing:
        evidence.append(f"{label} · missing or incomplete")
        actions.append(f"Publish a complete {label.lower()} page and link it from the website.")
    # Inspect catalog and home independently so a generic catalog page cannot hide home evidence.
    catalog = " ".join(pages[label][0] for label in ("Home", "Catalog") if label in pages)
    restricted = RESTRICTED.search(catalog)
    matches = {code for code, pattern in CATALOG_PATTERNS.items() if re.search(pattern, catalog, re.I)}
    mismatch = declared in CATALOG_PATTERNS and matches and declared not in matches
    if restricted:
        evidence.insert(0, f'Catalog excerpt · "{restricted[0]}"')
        actions.insert(0, "Send the catalog evidence and declared MCC to underwriting for restricted-goods review.")
    if mismatch:
        detected = ", ".join(CATEGORIES[code] for code in sorted(matches))
        evidence.insert(0, f"Declared {declared} ({CATEGORIES[declared]}) · observed {detected}")
        actions.insert(0, "Verify the merchant’s primary business and correct the declared MCC before activation.")
    if not restricted and not mismatch and (declared == "other" or declared not in matches):
        actions.append("Supply representative product listings so underwriting can confirm the declared category.")
    status = "risk" if restricted or mismatch else "review" if actions else "pass"
    return {
        "status": status, "source": source, "evidence": evidence, "actions": actions,
        "summary": {"risk": "Catalog requires underwriting review", "review": "Website has evidence gaps",
                    "pass": "Required policies and catalog found"}[status],
        "refund_gap": "Refund / Cancellation" in missing,
    }
