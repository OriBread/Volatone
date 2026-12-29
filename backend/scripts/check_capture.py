import argparse
from itertools import chain
from pathlib import Path

from volatone.ingestion.capture import format_report, read_capture_rows, summarise


def capture_files(paths: list[Path], parser: argparse.ArgumentParser) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if path.is_dir():
            matches = sorted(path.glob("bars-*.jsonl"), key=lambda item: item.name)
            if not matches:
                parser.error(f"No bars-*.jsonl files found in directory: {path}")
            files.extend(matches)
        elif path.is_file():
            files.append(path)
        else:
            parser.error(f"Not a file or directory: {path}")
    return files


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarize Volatone JSONL captures.")
    parser.add_argument("paths", type=Path, nargs="+", help="Capture file(s) or directory(s)")
    args = parser.parse_args()

    files = capture_files(args.paths, parser)
    for path in files:
        report = summarise(read_capture_rows(path))
        print(f"{path}\n{format_report(report)}")

    if len(files) > 1:
        combined_rows = chain.from_iterable(read_capture_rows(path) for path in files)
        print(f"COMBINED\n{format_report(summarise(combined_rows))}")


if __name__ == "__main__":
    main()
