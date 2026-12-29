"""Offline version of the original batch-screening command."""

import argparse
from pathlib import Path
from engine import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input_folder", default="./PDFs")
    parser.add_argument("--output_folder", default="./Texts")
    parser.add_argument(
        "--preset", default="health", choices=["health", "energy", "organization"]
    )
    parser.add_argument("--question", default="")
    parser.add_argument(
        "--max_tokens",
        type=int,
        help="Legacy compatibility only. Local extraction uses complete pages.",
    )
    args = parser.parse_args()
    if args.max_tokens is not None:
        print("No model token limit applies to this offline extractor.")
    folder = Path(args.input_folder)
    review = run(dict(preset=args.preset, question=args.question), folder)
    for warning in review["warnings"]:
        print(warning)
    results = run(
        dict(op="export", papers=review["papers"], output=args.output_folder), folder
    )
    for name in results["files"]:
        print(name)


if __name__ == "__main__":
    main()
