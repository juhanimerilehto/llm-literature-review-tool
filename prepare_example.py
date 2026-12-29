"""Generate three invented energy papers offline for trying the review desk."""

from pathlib import Path

import fitz


OUT = Path(__file__).resolve().parent / ".example-data"
INK = (0.08, 0.18, 0.27)
MUTED = (0.28, 0.36, 0.42)

# All places, observations and numerical results in these exercises are fictional.
PAPERS = [
    dict(
        file="01-wind.pdf",
        title="Wind ramps and the evening peak",
        market="Kivisumu",
        period="January to March 2032",
        metric="MAE",
        baseline="the previous day's hourly prices",
        model="a ridge regression with hourly wind ramps and a weekday indicator",
        question="Can a sudden drop in wind output explain the evening price peak?",
        finding="The largest improvement came between 17:00 and 20:00 on working days.",
        errors=(8.4, 6.3),
        accent=(0.04, 0.41, 0.39),
    ),
    dict(
        file="02-storage.pdf",
        title="Storage schedules in a coastal grid",
        market="Saarikajo",
        period="April to June 2032",
        metric="RMSE",
        baseline="the price in the same hour one week earlier",
        model="a neural network with scheduled battery discharges and demand estimates",
        question="Do planned battery releases help predict the price of electricity?",
        finding="The model missed two of the largest price spikes on low-demand weekends.",
        errors=(12.5, 11.0),
        accent=(0.23, 0.31, 0.56),
    ),
    dict(
        file="03-heating.pdf",
        title="Heating demand after a cold night",
        market="Kuulasniemi",
        period="October to December 2032",
        metric="MAE",
        baseline="the mean price of the previous seven mornings",
        model="an ARIMA model with overnight temperature and district heating demand",
        question="Does overnight temperature improve forecasts of morning prices?",
        finding="The improvement was concentrated in the two hours after sunrise.",
        errors=(7.5, 6.0),
        accent=(0.61, 0.28, 0.15),
    ),
]


def paper(spec, number):
    accent = spec["accent"]
    baseline, model = spec["errors"]
    metric = spec["metric"]
    with fitz.open() as pdf:
        pdf.set_metadata(
            {
                "title": spec["title"],
                "author": "Fictional Energy Studies Desk",
                "subject": "Illustrative exercise. Invented data and findings.",
                "keywords": "synthetic, fictional, demo",
            }
        )
        page = pdf.new_page(width=595, height=842)

        def label(x, y, text, size=11, font="helv", color=INK):
            page.insert_text((x, y), text, fontsize=size, fontname=font, color=color)

        def paragraph(y, text):
            fit = page.insert_textbox(
                (48, y, 547, y + 71),
                text,
                fontsize=13.5,
                lineheight=1.35,
                fontname="helv",
                color=INK,
            )
            if fit < 0:
                raise ValueError(f"Paragraph does not fit in {spec['file']}")

        page.draw_rect((0, 0, 595, 9), color=None, fill=accent)
        label(48, 48, f"ENERGY STUDIES     /     PAPER 0{number}", 10, "hebo", accent)
        label(403, 48, "ILLUSTRATIVE EXAMPLE", 10, "hebo", accent)
        label(48, 105, spec["title"], 27, "tibo")
        label(
            48,
            134,
            "A fictional study. All prices and market observations are invented.",
            12,
            "helv",
            MUTED,
        )
        page.draw_line((48, 157), (547, 157), color=accent)

        label(48, 190, "RESEARCH QUESTION", 10, "hebo", accent)
        paragraph(
            204,
            f"{spec['question']} We study the fictional {spec['market']} electricity market "
            "using hourly observations from a simulated trading system.",
        )

        label(48, 300, "METHOD", 10, "hebo", accent)
        paragraph(
            314,
            f"We use {spec['model']}. "
            "The forecast horizon covers all 24 hours of the following day. "
            f"Our baseline uses {spec['baseline']}.",
        )

        label(48, 416, "EVALUATION", 10, "hebo", accent)
        paragraph(
            430,
            f"The test period runs from {spec['period']}. "
            f"We evaluate day-ahead electricity price forecasting models with {metric}, "
            "an error measure expressed in EUR/MWh.",
        )

        label(48, 533, "FINDINGS", 10, "hebo", accent)
        paragraph(
            547,
            f"The results show that our model reduces {metric} from {baseline:.1f} "
            f"to {model:.1f} EUR/MWh. {spec['finding']}",
        )

        page.draw_rect((48, 625, 547, 748), color=None, fill=(0.94, 0.96, 0.97))
        label(65, 651, f"Test error   /   {metric} in EUR/MWh", 11, "hebo")
        for y, text, value, color in (
            (677, "Reference", baseline, MUTED),
            (710, "Model", model, accent),
        ):
            label(65, y + 9, text, 12)
            page.draw_rect(
                (150, y, 150 + 285 * value / baseline, y + 10), color=None, fill=color
            )
            label(475, y + 9, f"{value:.1f}", 12, "hebo", color)

        page.draw_line((48, 782), (547, 782), color=accent)
        label(48, 807, "FICTIONAL ENERGY STUDIES DESK", 9, "hebo", MUTED)
        label(509, 807, "1 / 1", 10, "helv", MUTED)
        return pdf.tobytes(deflate=True, no_new_id=True)


def main():
    files = {OUT / p["file"]: paper(p, i) for i, p in enumerate(PAPERS, 1)}
    if any(path.exists() for path in files):
        raise SystemExit(f"Example PDF already exists in {OUT}. No files replaced.")
    OUT.mkdir(exist_ok=True)
    for path, content in files.items():
        with path.open("xb") as f:
            f.write(content)
    print(f"Created {len(files)} fictional papers in {OUT}")


if __name__ == "__main__":
    main()
