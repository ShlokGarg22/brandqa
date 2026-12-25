"""Analyze local creative images from the command line."""
import argparse
import json
from pathlib import Path

from .analysis import analyze_image, compare


def main():
    parser = argparse.ArgumentParser(description="Measure one or more creative images locally.")
    parser.add_argument("images", nargs="+", type=Path)
    parser.add_argument("--preview-width", type=int, default=360)
    args = parser.parse_args()
    reports = []
    for path in args.images:
        report, _ = analyze_image(path.read_bytes(), args.preview_width)
        reports.append(report)
    print(json.dumps({"images": [{"name": p.name, **r.to_dict()} for p, r in zip(args.images, reports)],
                      "comparison": compare(reports)}, indent=2))


if __name__ == "__main__":
    main()
