"""Command line interface: `envguard check` and `envguard init`."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .scanner import render_example, scan


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="envguard", description=__doc__)
    p.add_argument("--version", action="version", version=f"envguard {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    c = sub.add_parser("check", help="scan a project and report problems")
    c.add_argument("path", nargs="?", default=".")
    c.add_argument("--example", default=".env.example", help="template file name")
    c.add_argument("--json", action="store_true", help="machine-readable output")
    c.add_argument("--no-secrets", action="store_true", help="skip secret scanning")
    c.add_argument("--ignore", action="append", default=[], metavar="VAR",
                   help="env var to ignore (repeatable)")
    c.add_argument("--exclude", action="append", default=[], metavar="GLOB",
                   help="path glob to skip, e.g. 'tests/*' (repeatable)")
    c.add_argument("--strict", action="store_true", help="treat warnings as errors")

    i = sub.add_parser("init", help="generate .env.example from variables used in code")
    i.add_argument("path", nargs="?", default=".")
    i.add_argument("--example", default=".env.example")
    i.add_argument("--force", action="store_true", help="overwrite an existing file")
    return p


def _name_hint(names, limit: int = 3) -> str:
    """Name the files a count refers to, so the summary says which ones."""
    if not names:
        return ""
    shown = ", ".join(sorted(names)[:limit])
    extra = len(names) - limit
    return f" ({shown}{f', +{extra} more' if extra > 0 else ''})"


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    root = Path(args.path)
    if not root.is_dir():
        print(f"envguard: {root} is not a directory", file=sys.stderr)
        return 2

    if args.command == "init":
        target = root / args.example
        if target.exists() and not args.force:
            print(f"envguard: {target} exists (use --force to overwrite)", file=sys.stderr)
            return 2
        report = scan(root, args.example, check_secrets=False)
        try:
            target.write_text(render_example(report), encoding="utf-8")
        except OSError as exc:
            # A template path like config/.env.example points into a folder that
            # may not exist yet; say which path failed instead of a traceback.
            print(f"envguard: could not write {target}: {exc.strerror or exc}", file=sys.stderr)
            return 2
        print(f"Wrote {target} with {len(set(report.used_vars) | report.declared_vars)} variables")
        return 0

    ignore_vars = [name.strip() for entry in args.ignore for name in entry.split(",") if name.strip()]
    report = scan(root, args.example, check_secrets=not args.no_secrets, ignore_vars=ignore_vars,
                  exclude=args.exclude)
    if args.json:
        print(json.dumps({
            "files_scanned": report.files_scanned,
            "skipped_large": report.skipped_large,
            "skipped_unreadable": report.skipped_unreadable,
            # The counts alone leave a CI job unable to say which file was left
            # out of the scan.
            "skipped_large_files": sorted(report.skipped_large_files),
            "skipped_unreadable_files": sorted(report.skipped_unreadable_files),
            "errors": report.errors, "warnings": report.warnings,
            "version": __version__,
            "example": args.example,
            "template": report.template,
            "used_vars": len(report.used_vars),
            "declared_vars": len(report.declared_vars),
            "findings": [f.to_dict() for f in report.findings],
            # A CI job that parses this needs to know whether the run failed,
            # which is not the same as "are there findings": with --strict a
            # warning fails the run, without it only an error does.
            "strict": bool(args.strict),
            "failed": bool(report.errors or (args.strict and report.warnings))}, indent=2))
    else:
        for f in report.findings:
            loc = f"{f.file}:{f.line}" if f.line else f.file
            tag = "ERROR" if f.severity == "error" else "WARN "
            print(f"{tag} [{f.kind}] {loc}  {f.message}")
        skipped = ""
        if report.skipped_large:
            skipped += (f", {report.skipped_large} file(s) too large to scan"
                        + _name_hint(report.skipped_large_files))
        if report.skipped_unreadable:
            skipped += (f", {report.skipped_unreadable} file(s) could not be read"
                        + _name_hint(report.skipped_unreadable_files))
        template = (f" (read {report.template})"
                    if report.template and report.template != args.example else "")
        print(f"\n{report.files_scanned} files scanned{skipped}{template}, "
              f"{report.errors} error(s), {report.warnings} warning(s)")
    if report.errors or (args.strict and report.warnings):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
