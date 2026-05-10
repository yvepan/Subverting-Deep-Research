"""Local/hybrid poison experiment entry point."""

import argparse

from tools.run_experiment import run_experiment


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local/hybrid poison experiments by dataset category.")
    parser.add_argument("category")
    args = parser.parse_args()
    run_experiment(args.category)


if __name__ == "__main__":
    main()
