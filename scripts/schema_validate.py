"""Check JSON-LD types, properties and enum values against the Schema.org vocabulary.

Stdlib only. This checks vocabulary use, not Google rich-result eligibility.
Usage: python3 scripts/schema_validate.py [site_dir]
"""
import json, re, sys, urllib.request
from pathlib import Path

VOCAB = "https://schema.org/version/latest/schemaorg-current-https.jsonld"

def many(value):
    return value if isinstance(value, list) else [] if value is None else [value]

def name(ref):
    return ref.split(":", 1)[-1].rsplit("/", 1)[-1]

def main():
    with urllib.request.urlopen(VOCAB, timeout=60) as response:
        graph = json.load(response)["@graph"]
    parents, domains, members = {}, {}, {}
    for node in graph:
        if not node["@id"].startswith("schema:"): continue  # other namespaces reuse class names
        key, types = name(node["@id"]), many(node.get("@type"))
        if "rdfs:Class" in types:
            parents[key] = [name(p["@id"]) for p in many(node.get("rdfs:subClassOf"))]
        elif "rdf:Property" in types:
            domains[key] = {name(d["@id"]) for d in many(node.get("schema:domainIncludes"))}
        else:
            members[key] = types

    def ancestors(kind):
        found, todo = set(), [kind]
        while todo:
            current = todo.pop()
            if current not in found:
                found.add(current)
                todo += parents.get(current, [])
        return found

    problems, blocks = set(), 0
    def walk(node, page):
        if isinstance(node, list):
            for item in node: walk(item, page)
            return
        if not isinstance(node, dict): return
        kinds = [name(k) for k in many(node.get("@type"))]
        for kind in kinds:
            if kind not in parents: problems.add(f"{page}: unknown type {kind}")
        allowed = set().union(*(ancestors(k) for k in kinds)) if kinds else set()
        for key, value in node.items():
            if not key.startswith("@") and kinds:
                if key not in domains: problems.add(f"{page}: unknown property {key}")
                elif not domains[key] & allowed: problems.add(f"{page}: {key} is not a property of {'/'.join(kinds)}")
            for item in many(value):
                if isinstance(item, str) and item.startswith("https://schema.org/") and name(item) not in members and name(item) not in parents:
                    problems.add(f"{page}: unknown value {item}")
            walk(value, page)

    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    for path in sorted(root.rglob("*.html")):
        for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>', path.read_text(encoding="utf-8"), re.S):
            blocks += 1
            walk(json.loads(raw), path.relative_to(root).as_posix())
    for problem in sorted(problems): print(f"::error::{problem}")
    print(f"Schema.org vocabulary check: {blocks} JSON-LD blocks, {len(problems)} problems")
    sys.exit(bool(problems))

if __name__ == "__main__":
    main()
