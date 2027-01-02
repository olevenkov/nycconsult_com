"""Audit the published site for search and AI crawler problems (stdlib only)."""
import os
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin, urlsplit
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree as ET
import re

ORIGIN = "https://nycconsult.com"
AGENTS = ("Googlebot", "bingbot", "OAI-SearchBot", "ChatGPT-User", "GPTBot", "PerplexityBot", "ClaudeBot")


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.title, self.meta, self.canonical = "", {}, []
        self.h1, self.no_alt, self.links = 0, 0, []
        self.in_title = False
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self.in_title = True
        elif tag == "h1":
            self.h1 += 1
        elif tag == "meta":
            self.meta[(a.get("name") or a.get("property") or "").lower()] = a.get("content") or ""
        elif tag == "link" and a.get("rel") == "canonical":
            self.canonical.append(a.get("href"))
        elif tag == "img" and "alt" not in a:
            self.no_alt += 1
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])
        if tag in ("img", "script") and a.get("src"):
            self.links.append(a["src"])

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data


def fetch(url, agent="NYCConsult-audit"):
    """Return (status, final URL, headers, body); status 0 means no response."""
    request = urllib.request.Request(url, headers={"User-Agent": f"Mozilla/5.0 (compatible; {agent})"})
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return response.status, response.geturl(), response.headers, response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            return exc.code, url, exc.headers, ""
        except OSError as exc:
            failure = str(exc)
    return 0, url, {}, failure


def main():
    errors, warnings = [], []

    status, _, _, robots = fetch(ORIGIN + "/robots.txt")
    if status != 200:
        errors.append(f"robots.txt returned {status}")
    parser = RobotFileParser()
    parser.parse(robots.splitlines())
    for agent in AGENTS:
        status = fetch(ORIGIN + "/", agent)[0]
        if status != 200:
            errors.append(f"{agent} got {status} on the home page")

    for start, wanted in (("http://nycconsult.com/", ORIGIN + "/"), ("https://www.nycconsult.com/", ORIGIN + "/")):
        status, final, _, _ = fetch(start)
        if status != 200 or final != wanted:
            warnings.append(f"{start} ends at {final} ({status}), expected {wanted}")
    status = fetch(ORIGIN + "/audit-missing-page.html")[0]
    if status != 404:
        warnings.append(f"A missing page returns {status}, expected 404")

    status, _, _, sitemap = fetch(ORIGIN + "/sitemap.xml")
    urls = [n.text.strip() for n in ET.fromstring(sitemap).findall(".//{*}loc")] if status == 200 else []
    if not urls:
        errors.append(f"sitemap.xml returned {status} with no URLs")

    with ThreadPoolExecutor(6) as pool:
        results = dict(zip(urls, pool.map(fetch, urls)))

    titles, descriptions, links = defaultdict(list), defaultdict(list), defaultdict(set)
    for url, (status, final, headers, body) in results.items():
        path = urlsplit(url).path
        if status != 200 or final != url:
            errors.append(f"{path} returned {status} at {final}")
            continue
        page = Page(body)
        description = page.meta.get("description", "").strip()
        title = " ".join(page.title.split())
        if not title:
            errors.append(f"{path} has no title")
        if not description:
            errors.append(f"{path} has no description")
        if page.canonical != [url]:
            errors.append(f"{path} has canonical {page.canonical}")
        if "noindex" in (page.meta.get("robots", "") + (headers.get("X-Robots-Tag") or "")).lower():
            errors.append(f"{path} is set to noindex")
        for agent in AGENTS:
            if not parser.can_fetch(agent, url):
                errors.append(f"robots.txt blocks {agent} from {path}")
        if page.h1 != 1:
            warnings.append(f"{path} has {page.h1} main headings")
        if page.no_alt:
            warnings.append(f"{path} has {page.no_alt} images without alt text")
        if len(title) > 70:
            warnings.append(f"{path} title is {len(title)} characters and may be cut off")
        if len(description) > 170:
            warnings.append(f"{path} description is {len(description)} characters and may be cut off")
        titles[title].append(path)
        descriptions[description].append(path)
        for link in page.links:
            links[urldefrag(urljoin(url, link))[0]].add(path)

    for kind, found in (("title", titles), ("description", descriptions)):
        for paths in found.values():
            if len(paths) > 1:
                warnings.append(f"Same {kind} on {', '.join(paths)}")

    status, _, _, llms = fetch(ORIGIN + "/llms.txt")
    if status != 200:
        errors.append(f"llms.txt returned {status}")
    for link in re.findall(r"\]\((https?://[^)\s]+)\)", llms):
        links[urldefrag(link)[0]].add("/llms.txt")

    internal = [u for u in links if urlsplit(u).hostname == "nycconsult.com" and u not in results]
    with ThreadPoolExecutor(6) as pool:
        for url, result in zip(internal, pool.map(fetch, internal)):
            if result[0] != 200:
                errors.append(f"Broken link {url} ({result[0]}) on {', '.join(sorted(links[url]))}")

    # Directory links must resolve to the same URL used in the sitemap.
    routes = [(f"/{section}/", f"/{section}/index.html") for section in
              ("insights", "services", "industries", "experience", "approach", "engagement")]
    routes += [("/index.html", "/"), ("/services/cloud-migration.html?src=test&src=two",
                                      "/services/cloud-migration.html?src=test&src=two")]
    for host in (ORIGIN, "https://www.nycconsult.com"):
        for path, expected in routes:
            status, final, _, _ = fetch(host + path)
            if status != 200 or final != ORIGIN + expected:
                errors.append(f"Route {host}{path} returned {status} at {final}")

    report = [f"## Live site audit: {len(results)} pages, {len(errors)} errors, {len(warnings)} warnings"]
    report += [f"- ERROR: {e}" for e in sorted(errors)] + [f"- Warning: {w}" for w in sorted(warnings)]
    text = "\n".join(report)
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write(text + "\n")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
