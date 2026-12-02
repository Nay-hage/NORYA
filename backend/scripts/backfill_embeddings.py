import argparse
import json
import sys

from backend.app.services.embedding_backfill import backfill_frame_embeddings


def parse_args():
    parser = argparse.ArgumentParser(
        description="Generate semantic embeddings for eligible existing frames."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate eligibility without loading the model or writing data.",
    )
    return parser.parse_args()


def report_error(frame_id, error):
    print(f"Frame {frame_id} failed: {error}", file=sys.stderr)


if __name__ == "__main__":
    arguments = parse_args()
    summary = backfill_frame_embeddings(
        dry_run=arguments.dry_run,
        report_error=report_error,
    )
    print(json.dumps(summary, indent=2))
