"""Train an experimental model from reviewed labels.

Use `python -m engine.train`. Synthetic labels are available only for research
reproduction with the explicit `--allow-synthetic` flag and are not hiring truth.
"""
import argparse

from .model import train

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-synthetic", action="store_true", help="reproduce the research-only synthetic experiment")
    parser.add_argument("--folds", type=int, default=5, help="cross-validation folds (default: 5)")
    args = parser.parse_args()
    print(train(folds=args.folds, allow_synthetic=args.allow_synthetic))
