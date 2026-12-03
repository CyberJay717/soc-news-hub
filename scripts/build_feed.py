#!/usr/bin/env python3
"""Turn public RSS/Atom feeds into a small, safe static JSON archive.

Runs in GitHub Actions, not in GitHub Pages. Stdlib only.
"""
from __future__ import annotations

import hashlib
import html
import ipaddress
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES_PATH = ROOT / "sources.json"
OUT_PATH = ROOT / "site" / "data" / "articles.json"
DAYS_TO_KEEP = 14
MAX_PER_SOURCE = 250
MAX_FEED_BYTES = 2_000_000
HTTP_TIMEOUT = 15
ATOM = "{http://www.w3.org/2005/Atom}"
DC = "{http://purl.org/dc/elements/1.1/}"


class TextOnly(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.fragments: list[str] = []
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.skip_depth += 1
        elif tag in {"br", "p", "div", "li"}:
            self.fragments.append(" ")

    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self.skip_depth:
            self.skip_depth -= 1
        elif tag in {"p", "div", "li"}:
            self.fragments.append(" ")

    def handle_data(self, data):
        if not self.skip_depth:
            self.fragments.append(data)


def plain_text(value: str | None, limit: int) -> str:
    parser = TextOnly()
    parser.feed(value or "")
    cleaned = re.sub(r"\s+", " ", html.unescape("".join(parser.fragments))).strip()
    return cleaned[:limit].rstrip()


def valid_web_url(url: str | None) -> str | None:
    if not url or not isinstance(url, str):
        return None
    try:
        parsed = urllib.parse.urlsplit(url.strip())
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            return None
        hostname = parsed.hostname.strip(".").lower()
        if hostname in {"localhost", "localhost.localdomain"} or hostname.endswith(".localhost"):
            return None
        try:
            ip = ipaddress.ip_address(hostname)
            if not ip.is_global:
                return None
        except ValueError:
            pass
        return url.strip()
    except ValueError:
        return None


def canonical_link(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    query = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    query = sorted((k, v) for k, v in query if not k.lower().startswith("utm_") and k.lower() not in {"gclid", "fbclid", "mc_cid", "mc_eid"})
    path = parsed.path.rstrip("/") or "/"
    return urllib.parse.urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), path, urllib.parse.urlencode(query), ""))


def parse_date(value: str | None, now: datetime) -> datetime:
    if not value:
        return now
    try:
        candidate = parsedate_to_datetime(value)
    except (ValueError, TypeError, IndexError):
        try:
            candidate = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (ValueError, TypeError):
            return now
    if candidate.tzinfo is None:
        candidate = candidate.replace(tzinfo=timezone.utc)
    candidate = candidate.astimezone(timezone.utc)
    if candidate > now + timedelta(hours=6):
        return now
    return candidate


def node_text(node: ET.Element, *tags: str) -> str:
    for tag in tags:
        child = node.find(tag)
        if child is not None and child.text:
            return child.text
    return ""


def parse_feed(payload: bytes, source: dict, now: datetime) -> list[dict]:
    root = ET.fromstring(payload)
    root_kind = root.tag.rsplit("}", 1)[-1].lower()
    if root_kind == "feed":
        entries = root.findall(f"{ATOM}entry")
        is_atom = True
    else:
        entries = root.findall("./channel/item")
        if not entries and root_kind == "rdf":
            entries = [e for e in root.iter() if e.tag.rsplit("}", 1)[-1] == "item"]
        is_atom = False

    results: list[dict] = []
    for entry in entries[:600]:
        title = plain_text(node_text(entry, f"{ATOM}title" if is_atom else "title"), 260)
        if is_atom:
            link = next((el.attrib.get("href", "") for el in entry.findall(f"{ATOM}link") if el.attrib.get("rel", "alternate") == "alternate"), "")
            summary = node_text(entry, f"{ATOM}summary", f"{ATOM}content")
            published = node_text(entry, f"{ATOM}published", f"{ATOM}updated")
        else:
            link = node_text(entry, "link")
            summary = node_text(entry, "description", "{http://purl.org/rss/1.0/modules/content/}encoded")
            published = node_text(entry, "pubDate", f"{DC}date", "date")
        link = valid_web_url(link)
        if not title or not link:
            continue
        published_at = parse_date(published, now)
        if published_at < now - timedelta(days=DAYS_TO_KEEP):
            continue
        clean_link = canonical_link(link)
        results.append({
            "id": hashlib.sha256(clean_link.encode("utf-8")).hexdigest()[:20],
            "title": title,
            "url": link,
            "summary": plain_text(summary, 420),
            "published_at": published_at.isoformat().replace("+00:00", "Z"),
            "source_id": source["id"],
            "source": source["name"],
            "category": source["category"],
        })
    return results


def fetch_feed(source: dict, now: datetime) -> list[dict]:
    url = valid_web_url(source.get("url"))
    if not url:
        raise ValueError(f"HTTPS source URL is invalid: {source.get('id')}")
    req = urllib.request.Request(url, headers={"User-Agent": "SOC-News-Hub-OpenSource/0.1 (public RSS index)", "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"})
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as response:
        if response.geturl() != url and not valid_web_url(response.geturl()):
            raise ValueError("Unsafe feed redirect")
        payload = response.read(MAX_FEED_BYTES + 1)
    if len(payload) > MAX_FEED_BYTES:
        raise ValueError("Feed exceeds 2MB safety limit")
    return parse_feed(payload, source, now)


def curated_archive(existing: list[dict], incoming: list[dict], sources: list[dict], now: datetime) -> list[dict]:
    allowed = {src["id"]: src for src in sources if src.get("enabled", True)}
    cutoff = now - timedelta(days=DAYS_TO_KEEP)
    combined: dict[str, dict] = {}
    # Existing items first; fresh RSS entries can replace them.
    for item in existing + incoming:
        if not isinstance(item, dict) or item.get("source_id") not in allowed:
            continue
        url = valid_web_url(item.get("url"))
        if not url:
            continue
        dt = parse_date(item.get("published_at"), now)
        if dt < cutoff:
            continue
        source = allowed[item["source_id"]]
        title = plain_text(item.get("title"), 260)
        if not title:
            continue
        clean_link = canonical_link(url)
        item_id = hashlib.sha256(clean_link.encode("utf-8")).hexdigest()[:20]
        combined[item_id] = {
            "id": item_id, "title": title, "url": url,
            "summary": plain_text(item.get("summary"), 420),
            "published_at": dt.isoformat().replace("+00:00", "Z"),
            "source_id": source["id"], "source": source["name"], "category": source["category"],
        }
    sorted_articles = sorted(combined.values(), key=lambda a: a["published_at"], reverse=True)
    counters: dict[str, int] = {}
    limited = []
    for item in sorted_articles:
        source_id = item["source_id"]
        if counters.get(source_id, 0) < MAX_PER_SOURCE:
            limited.append(item)
            counters[source_id] = counters.get(source_id, 0) + 1
    return limited


def main() -> int:
    now = datetime.now(timezone.utc)
    data = json.loads(SOURCES_PATH.read_text(encoding="utf-8"))
    sources = [s for s in data.get("sources", []) if s.get("enabled", True)]
    if not sources:
        print("No enabled public sources.")
        return 1
    if len({s["id"] for s in sources}) != len(sources):
        print("Duplicate source IDs in sources.json.", file=sys.stderr)
        return 1
    existing = {}
    if OUT_PATH.exists():
        existing = json.loads(OUT_PATH.read_text(encoding="utf-8"))
    incoming: list[dict] = []
    succeeded = 0
    with ThreadPoolExecutor(max_workers=min(6, len(sources))) as pool:
        jobs = {pool.submit(fetch_feed, source, now): source for source in sources}
        for job in as_completed(jobs):
            source = jobs[job]
            try:
                found = job.result()
                incoming.extend(found)
                succeeded += 1
                print(f"OK: {source['name']}: {len(found)} recent articles")
            except (urllib.error.URLError, ET.ParseError, ValueError, OSError, TimeoutError) as exc:
                print(f"WARN: {source['name']}: {exc}", file=sys.stderr)

    items = curated_archive(existing.get("articles", []), incoming, sources, now)
    published = {
        "generated_at": now.isoformat().replace("+00:00", "Z"),
        "last_successful_fetch": now.isoformat().replace("+00:00", "Z") if succeeded else existing.get("last_successful_fetch"),
        "articles": items,
        "sources": [{"id": s["id"], "name": s["name"], "category": s["category"]} for s in sources],
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(published, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Output: {len(items)} retained articles, {succeeded}/{len(sources)} sources fetched")
    # Existing cached data stays live if upstream feeds have transient failures.
    return 0 if succeeded or items else 1


if __name__ == "__main__":
    raise SystemExit(main())
