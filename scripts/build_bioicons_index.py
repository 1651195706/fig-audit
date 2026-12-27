"""Build the pinned catalog using the upstream manifest and recursive tree only."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import subprocess
import urllib.request

PIN = "30f1dd71314bf99d22668318769e5f91834660ee"
REPO = "duerrsimon/bioicons"
TREE = f"repos/{REPO}/git/trees/{PIN}?recursive=1"
RAW = f"https://raw.githubusercontent.com/{REPO}/{PIN}/static/icons/"
OUT = Path(__file__).resolve().parents[1] / "docs/bioicons-index.json"
ALIASES = {
    "细胞":"cell", "膜":"membrane bilayer", "抗体":"antibody antibodies immunoglobulin",
    "受体":"receptor", "小鼠":"mouse mice", "病毒":"virus viral", "蛋白":"protein",
    "核酸":"dna rna nucleic", "器官":"organ physiology", "实验器材":"lab apparatus",
    "肿瘤":"cancer oncology tumour tumor", "免疫":"immune immunology lymphocyte",
    "药":"drug pill syringe capsule", "细胞核":"nucleus", "线粒体":"mitochond",
    "抗原":"antigen", "巨噬细胞":"macrophage", "神经":"neuron neuro", "血液":"blood",
    "心脏":"heart", "肺":"lung", "肝脏":"liver", "细菌":"bacteria", "注射器":"syringe",
    "基因":"gene genetics", "实验室":"laboratory lab", "动物":"animal", "人":"human"
}


def read(url):
    with urllib.request.urlopen(url, timeout=45) as res:
        return json.load(res)


def fetch():
    try:
        tree = read("https://api.github.com/" + TREE)
    except OSError:
        tree = json.loads(subprocess.check_output(["gh", "api", TREE], timeout=60))
    return read(RAW + "icons.json"), tree


def key(path):
    return path.casefold().replace(" ", "_").replace("..svg", ".svg")


def build(records, tree):
    if tree["sha"] != PIN or tree["truncated"]:
        raise ValueError("Incomplete tree or wrong commit")
    paths = [item["path"][13:] for item in tree["tree"] if item["type"] == "blob"
             and item["path"].startswith("static/icons/") and item["path"].lower().endswith(".svg")]
    lookup = {key(path):path for path in paths}
    if len(lookup) != len(paths):
        raise ValueError("Ambiguous paths")
    result, seen = [], set()
    for i, item in enumerate(records, 1):
        stem = "{license}/{category}/{author}/{name}".format(**item)
        # Upstream metadata truncates at the first dot, including decimal timepoints.
        matches = [lookup[key(stem + suffix)] for suffix in (".svg", ".drawio.svg", ".5h.svg")
                   if key(stem + suffix) in lookup]
        if len(matches) != 1 or matches[0] in seen:
            raise ValueError(f"Missing, ambiguous or reused path for {stem}: {matches}")
        seen.add(matches[0])
        result.append(dict(id=i, **item, path=matches[0]))
    if len(result) != 2804:
        raise ValueError("Unexpected catalog length")
    return dict(commit=PIN, aliases=ALIASES, icons=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", type=Path, help="Directory containing icons.json and tree.json")
    args = parser.parse_args()
    inputs = (json.loads((args.local / f).read_bytes()) for f in ("icons.json", "tree.json")) if args.local else fetch()
    data = build(*inputs)
    packed = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    OUT.write_bytes(packed + b"\n")
    print(len(data["icons"]), "verified unique paths,", len(packed), "bytes,", len(gzip.compress(packed)), "gzip")
    print(Counter(row["license"] for row in data["icons"]))
