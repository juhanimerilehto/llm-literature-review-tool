"""Independent PDF fixtures plus an optional audit using the separately stored public papers."""

import json
from pathlib import Path
import tempfile
import unittest
from io import BytesIO

from openpyxl import load_workbook
import fitz
import engine


class Screening(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def pdf(self, file, *texts):
        with fitz.open() as pdf:
            for text in texts:
                page = pdf.new_page()
                page.insert_textbox((30, 30, 560, 800), text)
            pdf.save(self.root / file)

    def run_op(self, **args):
        return engine.run(args, self.root)

    def export(self, doc):
        return self.run_op(
            op="export", papers=doc["papers"], output=str(self.root / "out")
        )

    def test_duplicates_blank_broken_and_missing(self):
        with self.assertRaises(ValueError):
            self.run_op()
        self.pdf("a.pdf", "")
        (self.root / "copy.pdf").write_bytes((self.root / "a.pdf").read_bytes())
        (self.root / "broken.pdf").write_bytes(b"Not a PDF")
        doc = self.run_op()
        self.assertEqual(len(doc["papers"]), 1)
        self.assertEqual(doc["papers"][0]["status"], "no_text")
        self.assertIsNone(doc["papers"][0]["fields"]["question"]["page"])
        self.assertEqual(
            doc["duplicates"], [{"file": "copy.pdf", "duplicate_of": "a.pdf"}]
        )
        self.assertGreaterEqual(len(doc["warnings"]), 2)

    def test_example_cache_invalidated_by_changed_source(self):
        self.pdf("a.pdf", "A trusted market forecast.")
        data = engine.run({}, self.root)
        (self.root / "example-review-v2.json").write_text(
            json.dumps({"fingerprint": engine._fingerprint(self.root), "review": data}),
            encoding="utf-8",
        )
        self.assertTrue(engine.run({"op": "example"}, self.root)["cached"])
        path = self.root / "a.pdf"
        path.write_bytes(path.read_bytes() + b"\n")
        self.assertFalse(engine.run({"op": "example"}, self.root).get("cached"))
        with self.assertRaisesRegex(ValueError, "changed"):
            engine.run(
                dict(
                    op="page", file="a.pdf", page=1, sha256=data["papers"][0]["sha256"]
                ),
                self.root,
            )

    def test_approved_passages_reverified_and_missing_reasons(self):
        self.pdf(
            "a.pdf",
            "A community trial for older adults.",
            "A randomized design enrolled 40 participants.",
        )
        doc = self.run_op(preset="health", question="How many participants enrolled?")
        p = doc["papers"][0]
        self.assertEqual(p["fields"]["question"]["page"], 2)
        self.assertEqual(p["fields"]["relevance"]["page"], 1)
        p["decision"] = "exclude"
        with self.assertRaisesRegex(ValueError, "reason"):
            self.export(doc)
        p["reason"] = "Different intervention"
        field = p["fields"]["question"]
        field["accepted"] = True
        field["page"] = 1
        with self.assertRaisesRegex(ValueError, "verify"):
            self.export(doc)
        field["page"] = 2
        old = (self.root / "a.pdf").read_bytes()
        (self.root / "a.pdf").write_bytes(old + b"\n")
        with self.assertRaisesRegex(ValueError, "changed"):
            self.export(doc)
        (self.root / "a.pdf").write_bytes(old)
        self.export(doc)
        self.assertIn(
            "Different intervention",
            (self.root / "out/a.txt").read_text(encoding="utf-8"),
        )
        with self.assertRaises(FileExistsError):
            self.export(doc)

    def test_highlight_and_bad_page(self):
        self.pdf(
            "a.pdf", "An introductory chapter.", "Wind and solar power are studied."
        )
        opts = dict(op="page", file="a.pdf", quote="Wind and solar power")
        result = self.run_op(**opts, page=2)
        self.assertTrue(result["matched"])
        self.assertTrue(result["image"].startswith("data:image/png;base64,"))
        self.assertFalse(self.run_op(**opts, page=1)["matched"])
        with self.assertRaises(ValueError):
            self.run_op(**opts, page=3)
        with self.assertRaises(ValueError):
            self.run_op(op="page", file="../a.pdf", page=1)

    def test_references_are_not_results_but_appendices_remain_searchable(self):
        self.pdf(
            "a.pdf",
            "Market performance was collected.\nReferences\nSmith, Benchmark RMSE results.",
            "Doe, Forecasting wholesale prices using MAPE.\nAppendix A\nThe wind forecast achieved a MAE of 1.1.",
        )
        p = self.run_op(question="Which wind forecast?")["papers"][0]
        self.assertEqual(p["metrics"], ["MAE"])
        self.assertEqual(p["fields"]["question"]["page"], 2)
        self.assertNotIn("Doe", p["fields"]["question"]["quote"])
        self.export({"papers": [p]})

    def test_incompatible_measures(self):
        self.pdf("a.pdf", "We use a rolling window with an RMSE of 0.62.")
        self.pdf("b.pdf", "The model achieved a MAE of 1.1.")
        doc = self.run_op(question="What was the test set size?")
        self.assertIn("Different error measures", " ".join(doc["warnings"]))
        self.assertIsNone(doc["papers"][0]["fields"]["question"]["page"])

    def test_finnish_grouped_counts_in_both_orders_and_excel(self):
        self.pdf(
            "counts.pdf",
            "Keski-Suomen Kiekko ry 1234567-8 lisenssit 1 234\n"
            "Virta ry 12 345 678 harrastajaa\n"
            "Ranta ry 9999999-0 5 432\n"
            "Urheilu ry lisenssit 1 23\n"
            "Haka ry 98 76 harrastajaa",
        )
        review = self.run_op(preset="organization")
        rows = review["papers"][0]["organizations"]
        expected = ["1234", "12345678", "5432", "NA", "NA"]
        self.assertEqual([r["personnel"] for r in rows], expected)
        self.assertIn("lisenssit 1 234", rows[0]["quote"])
        self.export(review)
        book = load_workbook(BytesIO((self.root / "out/counts.xlsx").read_bytes()))
        self.assertEqual([row[2] for row in list(book.active.values)[1:]], expected)
        book.close()

    def test_organization_preserves_full_name_missing_values_and_precedence(self):
        self.pdf(
            "clubs.pdf",
            "Club A, Helsinki ry 1234567-8 personnel 200 lisenssit 32\n"
            "Virta ry harrastajat 57\nRanta ry 9999999-0",
        )
        doc = self.run_op(preset="organization")
        self.export(doc)
        book = load_workbook(BytesIO((self.root / "out/clubs.xlsx").read_bytes()))
        self.assertEqual(
            list(book.active.values),
            [
                ("Name", "business ID", "personnel"),
                ("Club A, Helsinki ry", "1234567-8", "32"),
                ("Virta ry", "NA", "57"),
                ("Ranta ry", "9999999-0", "NA"),
            ],
        )
        book.close()


DATA = Path(__file__).resolve().parents[2] / "datasets/03"

# Topic-informed exploratory questions, never passed to the generic default review.
QUERIES = [
    "Which econometric models use Austrian exchange prices to explain other European markets?",
    "How does the neural network incorporate information from neighboring markets?",
    "How long is the rolling calibration window?",
    "Why use transfer learning to pool information across markets?",
    "Which Nordic system prices are forecast under market coupling?",
    "Which forecasting model was used in the Belgian EPEX market?",
    "Which Spanish market is included?",
    "What load forecast is used as an explanatory feature?",
    "Which Swedish and Belgian price zones are forecast?",
    "Which model classes are compared?",
]


@unittest.skipUnless((DATA / "reference.json").is_file(), "Public corpus not installed")
class CorpusAudit(unittest.TestCase):
    def test_retrieval_and_page_anchors(self):
        review = engine.run({}, DATA)
        papers = {p["file"]: p for p in review["papers"]}
        labels = json.loads((DATA / "reference.json").read_text(encoding="utf-8-sig"))
        hashes = json.loads((DATA / "provenance.json").read_text(encoding="utf-8-sig"))[
            "files"
        ]
        self.assertEqual(
            {name: p["sha256"] for name, p in papers.items()},
            {name: item["sha256"] for name, item in hashes.items()},
        )
        self.assertEqual(len(papers), len(labels))
        self.assertEqual(len(labels), len(QUERIES))
        scores = [0] * 4
        for label, query in zip(labels, QUERIES):
            p = papers[label["file"]]
            with fitz.open(DATA / p["file"]) as pdf:
                texts = [s.get_text() for s in pdf]
                pages = [engine._clean(t) for t in texts]
            _, candidates = engine._find_fields(
                engine._body_pages(texts), "energy", query
            )
            hits = [c["page"] == label["page"] for c in candidates]
            quotes = [
                same and label["quote"] in c["quote"]
                for same, c in zip(hits, candidates)
            ]
            for index, value in enumerate((hits[0], any(hits), quotes[0], any(quotes))):
                scores[index] += int(value)
            print(
                p["file"],
                "top page",
                candidates[0]["page"],
                "reference page",
                label["page"],
                "exact quote rank",
                quotes.index(True) + 1 if any(quotes) else "miss",
            )
            for passage in (label, p["fields"]["question"]):
                result = engine.run(dict(passage, op="page", file=p["file"]), DATA)
                self.assertTrue(result["matched"])
            for v in p["fields"].values():
                if v["page"]:
                    self.assertIn(v["quote"], pages[v["page"] - 1])
        self.assertGreaterEqual(scores[2], 6)
        self.assertGreaterEqual(scores[3], 8)
        print("Page hits @1 and @5, exact passage hits @1 and @5", scores)


if __name__ == "__main__":
    unittest.main()
