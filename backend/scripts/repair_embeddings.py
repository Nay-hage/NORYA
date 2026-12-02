import argparse
import json
import sys
from pathlib import Path

from backend.app.services.embedding_repair import repair_frame_embeddings


def parse_args():
    parser = argparse.ArgumentParser(
        description=(
            "Audit and repair E5 embeddings from persisted YOLO/OCR metadata. "
            "The command is dry-run unless --apply is explicitly supplied."
        )
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply per-frame transactional repairs after reviewing a dry-run.",
    )
    parser.add_argument(
        "--allow-remove-empty",
        action="store_true",
        help="Allow removal of an embedding whose reliable description is empty.",
    )
    parser.add_argument(
        "--frame-id",
        action="append",
        type=int,
        dest="frame_ids",
        help="Restrict the audit or repair to a frame ID; repeat as needed.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Optionally write the complete JSON report to this local path.",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Do not print JSON to stdout (requires --output).",
    )
    return parser.parse_args()


def report_error(frame_id, error):
    print(
        f"Frame {frame_id} repair failed: {type(error).__name__}: {error}",
        file=sys.stderr,
    )


if __name__ == "__main__":
    arguments = parse_args()
    if arguments.quiet and arguments.output is None:
        raise SystemExit("--quiet requires --output")
    if arguments.allow_remove_empty and not arguments.apply:
        print(
            "--allow-remove-empty has no effect without --apply.",
            file=sys.stderr,
        )
    summary = repair_frame_embeddings(
        dry_run=not arguments.apply,
        frame_ids=arguments.frame_ids,
        allow_remove_empty=arguments.allow_remove_empty,
        report_error=report_error,
    )
    output = json.dumps(summary, ensure_ascii=False, indent=2, default=str)
    if arguments.output is not None:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(output + "\n", encoding="utf-8")
    if not arguments.quiet:
        print(output)
