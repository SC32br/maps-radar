"""CLI entry point: python -m app.collect or python -m app.enrich."""

import sys


def main() -> None:
    print("Usage:")
    print("  python -m app.collect  - Run collection from map providers")
    print("  python -m app.enrich   - Run website enrichment")
    print("  uvicorn app.main:app   - Start dashboard server")


if __name__ == "__main__":
    main()
