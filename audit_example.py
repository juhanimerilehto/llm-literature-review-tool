"""Audit every field against the ten public PDFs and optionally prepare the opening view."""

import argparse
import json
from pathlib import Path
import engine
from studio import DATA


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--prepare",
        action="store_true",
        help="Save an example cache in the data directory",
    )
    args = parser.parse_args()
    sources = json.loads((DATA / "provenance.json").read_text(encoding="utf-8-sig"))[
        "files"
    ]
    fingerprint = engine._fingerprint(DATA)
    if {key: p["sha256"] for key, p in sources.items()} != fingerprint["files"]:
        raise ValueError("The PDF set differs from the original public corpus.")
    review = engine.run({}, DATA)
    counts = {
        "papers": len(review["papers"]),
        "pages": 0,
        "fields": 0,
        "located": 0,
        "highlighted": 0,
        "unresolved": [],
    }
    for paper in review["papers"]:
        counts["pages"] += paper["pages"]
        for field, v in paper["fields"].items():
            counts["fields"] += 1
            if not v["page"]:
                counts["unresolved"].append([paper["file"], field])
                continue
            page = engine.run(
                dict(v, op="page", file=paper["file"], sha256=paper["sha256"]), DATA
            )
            if v["quote"] not in page["text"]:
                raise ValueError("Missing quote")
            counts["located"] += 1
            counts["highlighted"] += int(page["matched"])
    print(json.dumps(counts, indent=2))
    if args.prepare:
        with (DATA / "example-review-v2.json").open("x", encoding="utf8") as f:
            json.dump(
                dict(fingerprint=fingerprint, review=review), f, ensure_ascii=False
            )


if __name__ == "__main__":
    main()
