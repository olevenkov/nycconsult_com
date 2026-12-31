"""Validate the exact static site staged for deployment (stdlib only)."""
import argparse
import json
import re
import sys
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, unquote
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree as ET

ORIGIN = "https://nycconsult.com"
HOSTS = {"nycconsult.com", "www.nycconsult.com"}
BOTS = ("Googlebot", "Bingbot", "OAI-SearchBot", "PerplexityBot")
class Page(HTMLParser):
    def __init__(self, path):
        super().__init__(convert_charrefs=True)
        self.path = path
        self.title = ""
        self.in_title = False
        self.meta = {}
        self.canon = []
        self.ids = set()
        self.links = []
        self.schemas = []
        self.schema = None
        self.h1 = 0
        self.feed(path.read_text(encoding="utf-8"))
        self.close()
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"): self.ids.add(a["id"])
        if tag == "a" and a.get("name"): self.ids.add(a["name"])
        if tag == "title": self.in_title = True
        if tag == "h1": self.h1 += 1
        if tag == "meta":
            self.meta[(a.get("name") or a.get("property") or "").lower()] = a.get("content") or ""
        if tag == "link" and "canonical" in (a.get("rel") or "").lower().split():
            self.canon.append(a.get("href") or "")
        if tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self.schema = []
        for key in ("href", "src"):
            if a.get(key) and tag in ("a", "link", "script", "img", "iframe", "source", "video", "audio"):
                self.links.append(a[key])
    def handle_endtag(self, tag):
        if tag == "title": self.in_title = False
        if tag == "script" and self.schema is not None:
            self.schemas.append("".join(self.schema))
            self.schema = None
    def handle_data(self, data):
        if self.in_title: self.title += data
        if self.schema is not None: self.schema.append(data)

def inspect(root):
    errors, warnings = set(), set()
    def error(code, path, detail): errors.add(f"{code} | {path} | {detail}")
    def warn(code, path, detail): warnings.add(f"{code} | {path} | {detail}")
    pages = {p.relative_to(root).as_posix(): Page(p) for p in sorted(root.rglob("*.html"))}
    def resolve(url):
        u = urlsplit(url)
        if u.scheme not in ("http", "https") or u.hostname not in HOSTS: return None
        path = unquote(u.path).lstrip("/")
        if not path or path.endswith("/"): path += "index.html"
        elif (root / path).is_dir(): path += "/index.html"
        return path, unquote(u.fragment)
    def check_link(url, source):
        try: target = resolve(url)
        except ValueError:
            error("invalid-url", source, url)
            return
        if target is None: return
        path, fragment = target
        if not (root / path).is_file():
            error("broken-link", source, url)
        elif fragment and path in pages and fragment not in pages[path].ids and not fragment.startswith(":~:text="):
            error("broken-fragment", source, url)
    sitemap = set()
    try:
        tree = ET.parse(root / "sitemap.xml")
        locs = [n.text.strip() for n in tree.findall(".//{*}loc") if n.text]
        if not locs: error("empty-sitemap", "sitemap.xml", "no URLs")
        for url in locs:
            if url in sitemap: error("duplicate-sitemap-url", "sitemap.xml", url)
            sitemap.add(url)
            if not url.startswith(ORIGIN + "/") or urlsplit(url).fragment or urlsplit(url).query:
                error("invalid-sitemap-url", "sitemap.xml", url)
            target = resolve(url)
            if target is None or target[0] not in pages:
                error("missing-sitemap-page", "sitemap.xml", url)
            elif pages[target[0]].canon != [url]:
                error("sitemap-canonical-mismatch", target[0], url)
    except (OSError, ET.ParseError, ValueError) as exc:
        error("invalid-sitemap", "sitemap.xml", type(exc).__name__)
    titles, canonicals = defaultdict(list), defaultdict(list)
    for path, page in pages.items():
        base = ORIGIN + ("/" if path == "index.html" else "/" + path)
        noindex = any("noindex" in page.meta.get(k, "").lower() for k in ("robots", "googlebot", "bingbot"))
        canonical = page.canon[0] if len(page.canon) == 1 else ""
        if not noindex:
            if not page.title.strip(): error("missing-title", path, "title")
            else: titles[" ".join(page.title.lower().split())].append(path)
            if not page.meta.get("description", "").strip(): error("missing-description", path, "description")
            if not page.h1: error("missing-h1", path, "h1")
            elif page.h1 > 1: warn("multiple-h1", path, str(page.h1))
            if not canonical.startswith(ORIGIN + "/") or urlsplit(canonical).query or urlsplit(canonical).fragment:
                error("invalid-canonical", path, str(page.canon))
            else:
                canonicals[canonical].append(path)
                target = resolve(canonical)
                if target is None or target[0] not in pages: error("canonical-target-missing", path, canonical)
                elif target[0] != path: warn("canonical-alias", path, canonical)
                elif canonical not in sitemap: error("missing-from-sitemap", path, canonical)
            if not page.schemas: warn("missing-jsonld", path, "no structured data")
            for field in ("og:title", "og:description", "og:image"):
                if not page.meta.get(field): warn("missing-social-metadata", path, field)
        if noindex and canonical in sitemap: error("noindex-in-sitemap", path, canonical)
        for index, raw in enumerate(page.schemas, 1):
            try:
                data = json.loads(raw, parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
                nodes = data if isinstance(data, list) else [data]
                if not nodes or any(not isinstance(n, dict) or not (n.get("@type") or n.get("@graph") or n.get("@id")) for n in nodes):
                    raise ValueError("expected JSON-LD object or graph")
            except (ValueError, TypeError):
                error("invalid-jsonld", path, f"block {index}")
        for link in page.links:
            check_link(urljoin(base, link), path)
    for title, paths in titles.items():
        if len(paths) > 1: error("duplicate-title", ", ".join(paths), title)
    for canonical, paths in canonicals.items():
        if len(paths) > 1: error("duplicate-canonical", ", ".join(paths), canonical)
    try:
        robots = (root / "robots.txt").read_text(encoding="utf-8")
        parser = RobotFileParser()
        parser.parse(robots.splitlines())
        if ORIGIN + "/sitemap.xml" not in (parser.site_maps() or []):
            error("robots-sitemap", "robots.txt", "missing sitemap declaration")
        for bot in BOTS:
            for url in sorted(sitemap | {ORIGIN + "/robots.txt", ORIGIN + "/llms.txt", ORIGIN + "/sitemap.xml"}):
                if not parser.can_fetch(bot, url): error("crawler-blocked", "robots.txt", f"{bot}: {url}")
    except OSError: error("missing-robots", "robots.txt", "file missing")
    try:
        llms = (root / "llms.txt").read_text(encoding="utf-8")
        urls = re.findall(r"\]\((https?://[^)\s]+)\)", llms)
        if not llms.strip() or not urls: error("empty-llms", "llms.txt", "no linked pages")
        for url in urls: check_link(url, "llms.txt")
    except OSError: error("missing-llms", "llms.txt", "file missing")
    return errors, warnings, len(pages)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    errors, warnings, count = inspect(args.root)
    previous = inspect(args.baseline)[0] if args.baseline else set()
    new = errors - previous
    for msg in sorted(warnings | (errors & previous)):
        print(f"::warning::{msg}")
    for msg in sorted(new):
        print(f"::error::{msg}")
    print(f"Checked {count} HTML files: {len(new)} blocking issues, {len(errors & previous)} pre-existing issues, {len(warnings)} warnings")
    sys.exit(bool(new))
