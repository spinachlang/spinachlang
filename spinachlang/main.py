"""The CLI of spinach"""

import sys
import argparse
import pathlib
from lark.exceptions import UnexpectedInput
from lark.exceptions import VisitError

from .errors import SpinachError
from .exit_code import ExitCode
from .spinach import Spinach


def read_code(path: str) -> str:
    """Open the spinach file"""
    if path == "-":
        return sys.stdin.read()
    p = pathlib.Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"Source file not found: {path}")
    if p.suffix.lower() != ".sph":
        raise ValueError(f"Expected a .sph file, got '{p.suffix}'")
    return p.read_text(encoding="utf-8")


def infer_output_path(
    input_path: str, language: str, provided: str | None
) -> pathlib.Path:
    """Name the output file: cwd, unless an explicit path is given via -o."""
    if provided and provided != "-":
        return pathlib.Path(provided)
    in_path = pathlib.Path(input_path)
    ext_map = {
        "qasm":   ".qasm",
        "json":   ".json",
        "cirq":   ".py",
        "quil":   ".quil",
        "latex":  ".tex",
        "qir":    ".ll",
        "braket": ".qasm",
    }
    return pathlib.Path(f"{in_path.stem}{ext_map[language]}")


def main() -> None:
    """CLI entry point"""
    parser = argparse.ArgumentParser(
        prog="spinachlang",
        description="Compile .sph Spinach source into target quantum backend.",
    )
    parser.add_argument(
        "source",
        help="Input .sph file, or '-' to read from stdin (output then goes to stdout).",
    )
    parser.add_argument(
        "-l",
        "--language",
        required=True,
        choices=["qasm", "cirq", "quil", "json", "latex", "qir", "braket"],
        help="Target compilation language.",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output path (default: inferred from source and language). Use '-' for stdout.",
    )
    args = parser.parse_args()

    try:
        code = read_code(args.source)
    except FileNotFoundError as e:
        sys.stderr.write(f"[File Error] {e}\n")
        sys.exit(ExitCode.FILE_NOT_FOUND)
    except ValueError as e:
        sys.stderr.write(f"[Input Error] {e}\n")
        sys.exit(ExitCode.INVALID_INPUT)
    except OSError as e:
        sys.stderr.write(f"[System Error] Failed to read file: {e}\n")
        sys.exit(ExitCode.READ_ERROR)

    try:
        compiled = Spinach.compile(code=code, language=args.language)
    except UnexpectedInput as e:
        sys.stderr.write(f"[Syntax Error] {str(e).splitlines()[0]}\n")
        sys.exit(ExitCode.INVALID_INPUT)
    except (SpinachError, VisitError, ValueError, KeyError) as e:
        sys.stderr.write(f"[Compile Error] {e}\n")
        sys.exit(ExitCode.INVALID_INPUT)

    to_stdout = args.output == "-" or (args.output is None and args.source == "-")
    try:
        if to_stdout:
            sys.stdout.write(compiled)
        else:
            out_path = infer_output_path(args.source, args.language, args.output)
            out_path.write_text(compiled, encoding="utf-8")
            sys.stderr.write(f"Compiled to: {out_path.resolve()}\n")
    except OSError as e:
        sys.stderr.write(f"[Write Error] Could not write output: {e}\n")
        sys.exit(ExitCode.WRITE_ERROR)


if __name__ == "__main__":
    main()
