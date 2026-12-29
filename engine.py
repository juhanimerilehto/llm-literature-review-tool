"""Local, extractive screening. Returned passages are candidates for human review."""

from __future__ import annotations

import base64
from collections import Counter
import hashlib
import threading

import json
import math
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unicodedata

import fitz

_PDF_LOCK = threading.RLock()


ENERGY = {
    "market": r"\b(?:market(?:s)?|power exchange|bidding zone|Nord Pool|EPEX|PJM|OMIE|EXAA)\b",
    "horizon": r"\b(?:forecast(?:ing)? horizon|day[ -]ahead|hours? ahead|one day ahead|intraday)\b",
    "method": r"\b(?:we (?:propose|introduce|use|apply|employ|develop)|our (?:method|model|approach)|neural network|regression|LSTM|LEAR|ARIMA)\b",
    "baseline": r"\b(?:benchmarks?|baselines?|na[iï]ve|reference model|compared (?:to|with)|comparison with)\b",
    "test_period": r"\b(?:test(?:ing)? (?:period|sample|set|data)|out.of.sample|evaluation period|calibration window|rolling window|validation period)\b",
    "metric": r"\b(?:r?MAE|RMSE|MSE|s?MAPE|mean absolute error|root mean squared error|pinball loss|quantile loss|CRPS)\b",
    "findings": r"\b(?:results (?:show|reveal|suggest|indicate|demonstrate)|we (?:find|show|conclude)|outperforms?|improves?|reduces?)\b",
}
HEALTH = {
    "relevance": r"\b(?:older adults?|elderly|community.dwelling|older people|physical activity|seniors?|aged \d+)\b",
    "objectives": r"\b(?:objectives?|purpose|aim(?:s|ed)?|investigated?|examin(?:e|ed)|evaluat(?:e|ed))\b",
    "design": r"\b(?:randomi[sz]ed|controlled trial|sample size|participants?|cohort|study design|follow.up|cross.sectional)\b",
    "findings": r"\b(?:outcomes?|significan(?:t|tly)|results|adherence|improved|confidence interval|effect size)\b",
}
ORG = {
    "name": r"\b(?:ry|rf|oy|club|seura|yhdistys)\b",
    "business_id": r"\b\d{7}[-–]\d\b",
    "personnel": r"lisens|harrastaj|practitioners?|personnel|osallistuj|jäsen|jäsent|henkilö",
}
PRESETS = {"energy": ENERGY, "health": HEALTH, "organization": ORG}
QUESTIONS = {
    "energy": "Which forecasting models and error measures are used for day-ahead electricity prices?",
    "health": "How effective are community physical activity interventions for older adults?",
    "organization": "Miten seuran lisenssit ja harrastajamäärät raportoitiin?",
}
STOP = set(
    "what how are does which this that with the and was were why did from per have has for into these those their its who when where about our used using study paper been can use they there".split()
)
METRICS = {
    "mae": "MAE",
    "mean absolute error": "MAE",
    "rmae": "rMAE",
    "rmse": "RMSE",
    "root mean squared error": "RMSE",
    "mse": "MSE",
    "mape": "MAPE",
    "smape": "sMAPE",
    "pinball loss": "pinball loss",
    "quantile loss": "quantile loss",
    "crps": "CRPS",
}


def _clean(text):
    return " ".join(unicodedata.normalize("NFKC", text).replace("\xad", "").split())


def _words(text):
    tokens = re.findall(r"[^\W_]+", _clean(text).casefold())
    return {
        t.rstrip("s") if len(t) > 4 else t
        for t in tokens
        if len(t) > 1 and t not in STOP
    }


def _body_pages(texts):
    """Exclude reference entries from ranking while retaining appendix page numbers."""
    heading = re.compile(r"(?:\d+\.?\s*)?(references|bibliography|appendix\b.*)", re.I)
    in_references = False
    result = []
    for text in texts:
        blocks = [[]]
        for line in text.splitlines():
            match = heading.fullmatch(line.strip())
            if match:
                if match[1].casefold().startswith("appendix"):
                    if in_references:
                        blocks.append([])
                    in_references = False
                else:
                    in_references = True
            if not in_references:
                blocks[-1].append(line)
        # Keep disjoint portions of the same page separate to avoid invented quotes.
        result.append("\n".join(_clean(" ".join(b)) for b in blocks if b))
    return result


def _sentences(pages):
    for number, text in enumerate(pages, 1):
        for sentence in re.split(r"\n|(?<=[.!?])\s+(?=[A-ZÄÖÅ0-9(\[])", text):
            if len(sentence) < 15 or re.match(
                r"(?i)(?:key ?words|index terms|arXiv)\b", sentence
            ):
                continue
            # Preserve literal substrings. Long table blocks need bounded windows.
            offset = 0
            while offset < len(sentence):
                end = min(offset + 420, len(sentence))
                if end < len(sentence):
                    end = max(offset + 280, sentence.rfind(" ", offset, end))
                piece = sentence[offset:end].strip()
                if len(piece) > 14:
                    yield number, piece
                if end == len(sentence):
                    break
                offset = sentence.find(" ", end - 80, end) + 1 or end


def _find_fields(pages, preset, question):
    candidates = list(_sentences(pages))
    terms = _words(question)
    bags = [_words(s) & terms for _, s in candidates]
    df = Counter(term for bag in bags for term in bag)
    weights = {t: math.log(1 + len(bags) / n) for t, n in df.items()}
    ranked = []
    for (number, sentence), bag in zip(candidates, bags):
        score = sum(weights[t] for t in sorted(bag)) / (1 + len(sentence) / 1800)
        if score > 0:
            ranked.append((score, number, sentence))
    ranked.sort(key=lambda hit: -hit[0])

    def passage(number=None, quote=""):
        return {"quote": quote, "page": number}

    fields = {"question": passage(*ranked[0][1:]) if ranked else passage()}
    for key, pattern in PRESETS[preset].items():
        regex = re.compile(pattern, re.I)
        best = 0
        fields[key] = passage()
        for number, sentence in candidates:
            hits = regex.findall(sentence)
            if not hits:
                continue
            score = 1 + 0.26 * min(len(hits), 3) + 0.25 * (65 <= len(sentence) <= 340)
            if key in ("metric", "test_period", "findings"):
                score += 0.5 * bool(re.search(r"\d", sentence))
            if key == "test_period":
                score += 0.6 * bool(re.search(r"\b(?:19|20)\d{2}\b", sentence))
            if key in ("market", "method", "design", "objectives"):
                score += 0.5 * bool(
                    re.search(r"\b(?:we|this study|this paper|our)\b", sentence, re.I)
                )
            if score > best:
                best = score
                fields[key] = passage(number, sentence)
    return fields, [passage(n, s) for _, n, s in ranked[:5]]


def _organizations(lines):
    """Conservative row parser. No estimate when a count is missing."""
    rows = []
    company = re.compile(ORG["business_id"])
    # Match the entire numeric run before validating grouping. A malformed
    # Finnish thousands separator must not yield a plausible partial count.
    quantity = r"(\d+(?:\s+\d+)*)\b"
    for page, page_lines in enumerate(lines, 1):
        for line in page_lines:
            match = company.search(line)
            name = re.search(r"^(.+?\b(?:ry|rf|oy|club)\b)", line, re.I)
            if not name and not match:
                continue
            label = (name[1] if name else line[: match.start()]).strip(" ,;:-")
            label = re.sub(r"\s*(?:Y-tunnus|business id)\s*$", "", label, flags=re.I)
            if not label or len(label) > 160:
                continue
            counts = line[match.end() :] if match else line[name.end() :]
            candidate = None
            for word in (
                r"lisens\w*|licen[cs]e holders?",
                r"harrastaj\w*|practitioners?",
                r"personnel|henkilö\w*|jäsen\w*|jäsent\w*",
            ):
                label_pattern = r"\b(?:" + word + r")\b"
                candidate = re.search(
                    label_pattern + r"\s*[:=]?\s*" + quantity, counts, re.I
                ) or re.search(r"\b" + quantity + r"\s+" + label_pattern, counts, re.I)
                if candidate:
                    break
            if not candidate:
                candidate = re.fullmatch(r"[\s,;:]*" + quantity, counts)
            count = "NA"
            if candidate and re.fullmatch(r"\d+|\d{1,3}(?:\s\d{3})+", candidate[1]):
                count = "".join(candidate[1].split())
            rows.append(
                {
                    "Name": label,
                    "business ID": match[0] if match else "NA",
                    "personnel": count,
                    "page": page,
                    "quote": line,
                }
            )
    return rows


def _review(path, preset, question):
    if not path.is_dir():
        raise FileNotFoundError(f"No PDF folder at {path}")
    names = sorted(
        (p for p in path.iterdir() if p.suffix.lower() == ".pdf" and p.is_file()),
        key=lambda p: p.name,
    )
    if not names:
        raise ValueError("The selected folder has no PDF files.")
    if preset not in PRESETS:
        raise ValueError("Choose an energy, health or organization preset.")
    warnings, duplicates, papers, seen = [], [], [], {}
    for file in names:
        try:
            content = file.read_bytes()
            digest = hashlib.sha256(content).hexdigest()
            if digest in seen:
                duplicates.append({"file": file.name, "duplicate_of": seen[digest]})
                continue
            with _PDF_LOCK, fitz.open(stream=content, filetype="pdf") as pdf:
                if pdf.needs_pass:
                    raise ValueError("Encrypted PDF, unlock before review")
                texts = [page.get_text() for page in pdf]
                title = _clean(pdf.metadata.get("title") or "")
                if not title:
                    title = next(
                        (
                            _clean(b[4])
                            for b in pdf[0].get_text("blocks")
                            if len(_clean(b[4])) > 14
                            and not b[4].lower().startswith("arxiv:")
                        ),
                        file.stem,
                    )
        except (ValueError, RuntimeError, OSError) as exc:
            warnings.append(f"{file.name} could not be read ({exc}). Review manually.")
            continue
        seen[digest] = file.name
        pages = [_clean(t) for t in texts]
        blank = [i for i, t in enumerate(pages, 1) if not t]
        flags = []
        if blank:
            flags.append(
                "No extractable text on pages "
                + ", ".join(map(str, blank))
                + ". Check scans manually."
            )
        body = pages if preset == "organization" else _body_pages(texts)
        fields, candidates = _find_fields(body, preset, question)
        metrics = (
            sorted(
                {
                    METRICS[m.casefold()]
                    for text in body
                    for m in re.findall(ENERGY["metric"], text, re.I)
                }
            )
            if preset == "energy"
            else []
        )
        orgs = []
        if preset == "organization":
            orgs = _organizations(
                [[_clean(line) for line in text.splitlines()] for text in texts]
            )
            if not orgs:
                flags.append(
                    "No identifiable organization rows. Verify layout and scans manually."
                )
            else:
                for key, column in [
                    ("name", "Name"),
                    ("business_id", "business ID"),
                    ("personnel", "personnel"),
                ]:
                    row = next((r for r in orgs if r[column] != "NA"), None)
                    if row:
                        fields[key] = {"quote": row["quote"], "page": row["page"]}
        if preset == "energy" and not metrics:
            flags.append("No error metric located. Do not rank this study.")
        warnings.extend(f"{file.name} · {flag}" for flag in flags)
        papers.append(
            dict(
                id=digest[:16],
                sha256=digest,
                title=title[:350],
                file=file.name,
                pages=len(pages),
                fields=fields,
                candidates=candidates,
                flags=flags,
                metrics=metrics,
                organizations=orgs,
                preset=preset,
                question=question,
                status="no_text"
                if not any(pages)
                else "partial"
                if blank
                else "review",
                decision="pending",
                reason="",
            )
        )
    if len({tuple(p["metrics"]) for p in papers}) > 1:
        warnings.append(
            "Different error measures detected. Compare only matching metrics, units, horizons, markets and test periods. No ranking is inferred."
        )
    return dict(
        papers=papers,
        warnings=warnings,
        duplicates=duplicates,
        question=question,
        preset=preset,
    )


def _page(folder, a):
    name = a["file"]
    if Path(name).name != name or Path(name).suffix.lower() != ".pdf":
        raise ValueError("Choose a PDF basename.")
    path = (folder / name).resolve()
    if path.parent != folder.resolve():
        raise ValueError("PDF must be inside the review folder.")
    raw = path.read_bytes()
    if a.get("sha256") and hashlib.sha256(raw).hexdigest() != a["sha256"]:
        raise ValueError(
            "The PDF changed. Re-open the review before checking this page."
        )
    with _PDF_LOCK, fitz.open(stream=raw, filetype="pdf") as pdf:
        number = int(a["page"])
        if not 1 <= number <= len(pdf):
            raise ValueError("Page out of range.")
        page = pdf[number - 1]
        text = _clean(page.get_text())
        quote = _clean(a.get("quote") or "")
        words = page.get_text("words")
        fragments = [_clean(w[4]) for w in words]
        joined = " ".join(fragments)
        start = joined.find(quote) if quote and quote in text else -1
        rects = {}
        if start >= 0:
            position = 0
            for word, part in zip(words, fragments):
                if position < start + len(quote) and position + len(part) > start:
                    key = word[5:7]
                    rects[key] = rects.get(key, fitz.Rect(word[:4])) | fitz.Rect(
                        word[:4]
                    )
                position += len(part) + 1
        if not rects and quote and quote in text:
            rects = dict(enumerate(page.search_for(quote)))
        for rect in rects.values():
            page.draw_rect(rect, color=None, fill=(1, 0.76, 0.10), fill_opacity=0.39)
        scale = min(1.7, 1900 / max(page.rect.width, page.rect.height))
        pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        image = "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode(
            "ascii"
        )
        return dict(text=text, image=image, matched=bool(rects), page=number)


def _fingerprint(folder):
    # Only the public example has a disk cache. Detect edits, additions and removals.
    return {
        "engine": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "pymupdf": fitz.VersionBind,
        "files": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.iterdir()
            if p.is_file() and p.suffix.lower() == ".pdf"
        },
    }


def _example(folder):
    source = folder / "example-review-v2.json"
    if source.is_file():
        try:
            stored = json.loads(source.read_text(encoding="utf-8"))
            if stored["fingerprint"] == _fingerprint(folder):
                batch = stored["review"]
                if {p["file"]: p["sha256"] for p in batch["papers"]} == stored[
                    "fingerprint"
                ]["files"]:
                    return {**batch, "cached": True}
        except (ValueError, KeyError, TypeError, OSError):
            pass
    return _review(folder, "energy", QUESTIONS["energy"])


def run(a: dict, data: Path):
    op = a.get("op", "review")
    folder = Path(a["path"]).expanduser() if a.get("path") else data
    if op == "example" and not a.get("path"):
        return _example(data)
    if op == "export":
        return _export(a, folder)
    if op == "page":
        return _page(folder, a)
    if op != "review":
        raise ValueError("Unknown operation.")
    preset = a.get("preset", "energy")
    return _review(
        folder, preset, (a.get("question") or "").strip() or QUESTIONS.get(preset, "")
    )


def _validate_export(papers, folder):
    if not isinstance(papers, list) or not papers:
        raise ValueError("Supply reviewed papers to export.")
    seen = set()
    for paper in papers:
        name = paper["file"]
        if (
            Path(name).name != name
            or Path(name).suffix.lower() != ".pdf"
            or name.casefold() in seen
        ):
            raise ValueError("Every paper needs a unique PDF basename.")
        seen.add(name.casefold())
        if paper.get("decision") not in ("include", "exclude", "pending"):
            raise ValueError(f"Check the screening decision for {name}.")
        if (
            paper["decision"] == "exclude"
            and not str(paper.get("reason") or "").strip()
        ):
            raise ValueError(f"Give an exclusion reason for {name}.")
        path = (folder / name).resolve()
        if path.parent != folder.resolve() or not path.is_file():
            raise FileNotFoundError(f"Cannot verify the original PDF {name}.")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != paper.get("sha256"):
            raise ValueError(
                f"{name} changed after review. Re-open it and verify passages again."
            )
        with _PDF_LOCK, fitz.open(stream=raw, filetype="pdf") as pdf:
            pages = {}
            evidence = [*paper["fields"].values(), *paper.get("organizations", [])]
            for field in evidence:
                if not field.get("accepted") and not field.get("quote"):
                    continue
                page = field["page"]
                quote = _clean(field["quote"])
                if type(page) is not int or page < 1 or page > len(pdf) or not quote:
                    raise ValueError(f"Missing page or passage in {name}.")
                if page not in pages:
                    pages[page] = _clean(pdf[page - 1].get_text())
                if quote not in pages[page]:
                    raise ValueError(
                        f"Cannot verify a passage on page {page} of {name}."
                    )


def _workbook(path, tables):
    from openpyxl import Workbook
    from openpyxl.cell import Cell
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    book = Workbook()
    book.remove(book.active)
    for title, headers, rows in tables:
        sheet = book.create_sheet(title)
        sheet.freeze_panes = "A2"
        for i, values in enumerate([headers, *rows]):
            cells = []
            for value in values:
                if isinstance(value, str) and len(value) > 32767:
                    raise ValueError("A text value exceeds the Excel cell limit.")
                cell = Cell(sheet, value=value)
                if isinstance(value, str):
                    cell.data_type = "s"
                cell.alignment = Alignment(wrap_text=True, vertical="top")
                if i == 0:
                    cell.font = Font(bold=True, color="FFFFFF")
                    cell.fill = PatternFill("solid", fgColor="233E55")
                cells.append(cell)
            sheet.append(cells)
        for i, key in enumerate(headers, 1):
            sheet.column_dimensions[get_column_letter(i)].width = (
                68 if key in ("Quote", "Title", "Question") else 25
            )
        sheet.auto_filter.ref = sheet.dimensions
    book.save(path)


def _export(a, folder):
    papers, destination = a["papers"], a.get("output")
    if not destination or not str(destination).strip():
        raise ValueError("Choose an output folder.")
    _validate_export(papers, folder)
    output = Path(destination).expanduser()
    output.mkdir(parents=True, exist_ok=True)
    records, passages = [], []
    with TemporaryDirectory(dir=output) as tmp:
        stage = Path(tmp)
        for p in papers:
            name = p["file"]
            records.append(
                [
                    name,
                    p["title"],
                    p.get("question", ""),
                    p["decision"],
                    p.get("reason", ""),
                    p["status"],
                    ", ".join(p.get("metrics", [])),
                    p["sha256"],
                ]
            )
            lines = [
                p["title"],
                name,
                p.get("question", ""),
                f"Screening decision — {p['decision']}",
                f"Reason — {p.get('reason', '')}",
                *p.get("flags", []),
            ]
            for key, field in p["fields"].items():
                label = "accepted" if field.get("accepted") is True else "candidate"
                if not field["quote"]:
                    label = (
                        "no extractable text"
                        if p["status"] == "no_text"
                        else "no passage located"
                    )
                passages.append([name, key, field["page"], label, field["quote"]])
                lines.append(
                    f"\n{key} · {label}"
                    + (
                        f" · page {field['page']}\n{field['quote']}"
                        if field["quote"]
                        else ""
                    )
                )
            (stage / Path(name).with_suffix(".txt")).write_text(
                "\n".join(lines) + "\n", encoding="utf-8"
            )
            if p["preset"] == "organization":
                keys = ["Name", "business ID", "personnel"]
                rows = [[item[k] for k in keys] for item in p["organizations"]]
                _workbook(
                    stage / Path(name).with_suffix(".xlsx"),
                    [("Organizations", keys, rows)],
                )
        workbook = stage / "review.xlsx"
        if workbook.exists():
            workbook = stage / "evidence-matrix.xlsx"
        if workbook.exists():
            raise ValueError(
                "Choose another filename for review.pdf or evidence-matrix.pdf."
            )
        _workbook(
            workbook,
            [
                (
                    "Review",
                    [
                        "File",
                        "Title",
                        "Question",
                        "Decision",
                        "Reason",
                        "Status",
                        "Metric mentions",
                        "SHA256",
                    ],
                    records,
                ),
                ("Evidence", ["File", "Field", "Page", "Review", "Quote"], passages),
            ],
        )
        (stage / "review.json").write_text(
            json.dumps(papers, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        paths = sorted(stage.iterdir())
        for path in paths:
            if (output / path.name).exists():
                raise FileExistsError(
                    f"{path.name} already exists. Choose a new output folder."
                )
        for path in paths:
            with (output / path.name).open("xb") as f:
                f.write(path.read_bytes())
        return {"files": [str((output / path.name).resolve()) for path in paths]}
