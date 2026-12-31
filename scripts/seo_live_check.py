"""Check the live site: deployed content, crawler access and external links (stdlib only).

Run from the repository root. Exits 1 on failures; warnings never fail the run.
Crawler checks send each bot's user-agent token from this machine's IP address, so
they find user-agent blocking but not rules that act on a crawler's real IP range.
"""
import argparse, os, re, subprocess, sys, time
import urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

ORIGIN = "https://nycconsult.com"
PLAIN = "Mozilla/5.0 (compatible; site-health-check/1.0)"
BOTS = ("Googlebot", "Bingbot", "OAI-SearchBot", "ChatGPT-User", "GPTBot", "ClaudeBot",
        "Claude-User", "Claude-SearchBot", "PerplexityBot", "Perplexity-User")

def fetch(url, agent=PLAIN, tries=3):
    for attempt in range(tries):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": agent, "Accept": "text/html,*/*"})
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.status, response.read(), dict(response.headers)
        except urllib.error.HTTPError as exc:
            status, body, headers = exc.code, b"", dict(exc.headers)
            if status < 500 and status != 429: break
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            status, body, headers = 0, str(exc).encode(), {}
        time.sleep(2 * (attempt + 1))
    return status, body, headers

def local_file(url):
    path = urlsplit(url).path.lstrip("/")
    return Path(path or "index.html")

def main():
    args = argparse.ArgumentParser()
    args.add_argument("--skip-external", action="store_true")
    args.add_argument("--wait", type=int, default=0, help="seconds to wait for a new deploy to reach the CDN")
    args = args.parse_args()
    failures, warnings = [], []

    urls = [n.text.strip() for n in ET.parse("sitemap.xml").findall(".//{*}loc")]
    urls += [f"{ORIGIN}/{name}" for name in ("robots.txt", "llms.txt", "sitemap.xml")]

    deadline = time.time() + args.wait

    def deployed(url):
        while (problem := compare(url)) and time.time() < deadline:
            time.sleep(15)
        return problem

    def compare(url):
        status, body, headers = fetch(url)
        if status != 200: return f"HTTP {status}: {url}"
        if body != local_file(url).read_bytes(): return f"live content differs from repository: {url}"
        if "noindex" in headers.get("X-Robots-Tag", headers.get("x-robots-tag", "")).lower():
            return f"X-Robots-Tag noindex: {url}"
    with ThreadPoolExecutor(8) as pool:
        failures += filter(None, pool.map(deployed, urls))
    print(f"Deployed content: {len(urls)} URLs checked")

    sample = [ORIGIN + "/", ORIGIN + "/robots.txt", ORIGIN + "/llms.txt", ORIGIN + "/sitemap.xml",
              ORIGIN + "/services/cloud-consulting.html"]
    for bot in BOTS:
        codes = [fetch(url, f"Mozilla/5.0 (compatible; {bot}/1.0)")[0] for url in sample]
        print(f"{bot}: {codes}")
        failures += [f"{bot} got HTTP {c}: {u}" for c, u in zip(codes, sample) if c != 200]

    missing = fetch(ORIGIN + "/no-such-page-health-check")[0]
    # A warning until the CloudFront error pages in infra/CLOUDFRONT.md (step 1) are set up.
    if missing != 404: warnings.append(f"missing page returned HTTP {missing}, expected 404")

    if not args.skip_external:
        links = {}
        files = subprocess.check_output(["git", "ls-files", "*.html", "llms.txt"], text=True).split()
        for name in files:
            text = Path(name).read_text(encoding="utf-8")
            for url in re.findall(r'<a\b[^>]*?href="(https?://[^"]+)"', text) + re.findall(r"\]\((https?://[^)\s]+)\)", text):
                if urlsplit(url).hostname not in ("nycconsult.com", "www.nycconsult.com"):
                    links.setdefault(url.replace("&amp;", "&"), name)
        for url, source in sorted(links.items()):
            status = fetch(url)[0]
            print(f"external {status}: {url}")
            if status in (404, 410): failures.append(f"broken external link ({status}) in {source}: {url}")
            elif status != 200: warnings.append(f"could not verify (HTTP {status}), check by hand: {url}")

    lines = [f"FAIL {f}" for f in failures] + [f"WARN {w}" for w in warnings]
    lines.append(f"{len(failures)} failures, {len(warnings)} warnings")
    print("\n".join(lines))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            summary.write("## Live SEO health\n\n" + "\n".join(f"- {l}" for l in lines) + "\n")
    sys.exit(bool(failures))

if __name__ == "__main__":
    main()
