"""Build the Help navigation/search index from local chapter content (stdlib only)."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HELP = ROOT / "backend" / "static" / "help"
CONTENT = HELP / "content"

def flatten(value):
    if isinstance(value, dict):
        return " ".join(flatten(v) for k, v in value.items() if k not in {"id", "chapter", "section", "src"})
    if isinstance(value, list):
        return " ".join(flatten(v) for v in value)
    return str(value) if value is not None else ""

def artifacts():
    coverage = json.loads((CONTENT / "coverage.json").read_text(encoding="utf-8"))
    chapters, index = [], []
    files = sorted((CONTENT / "chapters").glob("*.json"))
    for number, path in enumerate(files, 1):
        content = json.loads(path.read_text(encoding="utf-8"))
        chapter = {key: content[key] for key in ("id", "title", "summary", "level", "minutes")}
        chapter.update(number=number, file="content/chapters/" + path.name,
                       sections=[{"id": s["id"], "title": s["title"]} for s in content["sections"]],
                       modules=[{"route": r["route"], "label": r["title"]} for r in coverage["routes"]
                                if r["chapter"] == content["id"] and r["route"] != "help"])
        chapters.append(chapter)
        for section in content["sections"]:
            index.append({"chapter": content["id"], "chapterTitle": content["title"],
                          "section": section["id"], "title": section["title"],
                          "text": flatten(section), "order": len(index)})
    manifest = {"version": "1.0", "applicationVersion": "0.2 / Planning Studio",
                "updated": "2026-12-10", "language": "en", "chapters": chapters}
    output = {"content/manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
              "content/search-index.json": json.dumps(index, ensure_ascii=False, indent=2) + "\n"}
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["application_route", "manual_chapter", "manual_section", "business_topic"])
    for row in coverage["routes"]:
        writer.writerow([row["route"], row["chapter"], row.get("section", ""), row["title"]])
    output["feature_coverage.csv"] = stream.getvalue()
    digest = hashlib.sha256()
    for path in files + [CONTENT / "coverage.json"]:
        digest.update(path.relative_to(HELP).as_posix().encode())
        digest.update(path.read_text(encoding="utf-8").encode("utf-8"))
    output["content/content-sha256.txt"] = digest.hexdigest() + "\n"
    return output

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail if generated metadata/index is outdated")
    args = parser.parse_args()
    outputs = artifacts()
    stale = []
    for relative, content in outputs.items():
        path = HELP / relative
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                stale.append(relative)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="")
    if stale:
        raise SystemExit("Regenerate Help metadata with python backend/tools/build_help.py: " + ", ".join(stale))
    print(("Checked" if args.check else "Generated") + " Help navigation, search index and feature coverage.")

if __name__ == "__main__":
    main()
