#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Check local database availability against database-catalog.toml.

Resolves the database root from `--root`, `$BIO_DB_ROOT`, or a project-local
`config/databases.toml` (`root = "..."`). Works identically on shared HPC
storage and local workstations.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import tomllib

DEFAULT_CATALOG = (
    Path(__file__).resolve().parents[1] / "references" / "database-catalog.toml"
)
DEFAULT_CONFIG = Path("config/databases.toml")
REQUIRED_ENTRY_KEYS = (
    "name",
    "version",
    "path",
    "files",
    "stages",
    "skills",
    "url",
    "install_hint",
)


@dataclass(frozen=True, slots=True)
class DatabaseEntry:
    """One cataloged reference database."""

    name: str
    version: str
    path: str
    files: tuple[str, ...]
    stages: tuple[str, ...]
    skills: tuple[str, ...]
    optional: bool
    url: str
    notes: str
    install_hint: str


@dataclass(frozen=True, slots=True)
class DatabaseStatus:
    """Inspection outcome for one database under a resolved root."""

    name: str
    version: str
    status: str
    optional: bool
    resolved_path: str
    size_bytes: int
    missing_files: tuple[str, ...]
    url: str
    install_hint: str


def load_catalog(catalog_path: Path = DEFAULT_CATALOG) -> list[DatabaseEntry]:
    """Parse and validate all `[[database]]` entries from a TOML catalog."""
    raw = tomllib.loads(catalog_path.read_text(encoding="utf-8"))
    tables = raw.get("database")
    if not isinstance(tables, list) or not tables:
        raise ValueError(f"{catalog_path}: expected non-empty [[database]] list")
    entries: list[DatabaseEntry] = []
    seen_names: set[str] = set()
    for table in tables:
        missing = [key for key in REQUIRED_ENTRY_KEYS if key not in table]
        if missing:
            raise ValueError(f"{catalog_path}: entry missing keys {missing}: {table!r}")
        name = str(table["name"]).strip()
        if not name or name in seen_names:
            raise ValueError(
                f"{catalog_path}: empty or duplicate database name {name!r}"
            )
        seen_names.add(name)
        entries.append(
            DatabaseEntry(
                name=name,
                version=str(table["version"]),
                path=str(table["path"]),
                files=tuple(str(item) for item in table["files"]),
                stages=tuple(str(item) for item in table["stages"]),
                skills=tuple(str(item) for item in table["skills"]),
                optional=bool(table.get("optional", False)),
                url=str(table["url"]),
                notes=str(table.get("notes", "")),
                install_hint=str(table["install_hint"]),
            )
        )
    return entries


def resolve_root(
    cli_root: Path | None,
    config_path: Path = DEFAULT_CONFIG,
    *,
    env: dict[str, str] | None = None,
) -> Path:
    """Resolve BIO_DB_ROOT from --root, env var, or config/databases.toml."""
    if cli_root is not None:
        return cli_root.expanduser().resolve()
    environ = os.environ if env is None else env
    env_root = environ.get("BIO_DB_ROOT", "").strip()
    if env_root:
        return Path(env_root).expanduser().resolve()
    if config_path.is_file():
        data = tomllib.loads(config_path.read_text(encoding="utf-8"))
        configured = str(
            data.get("root") or data.get("databases", {}).get("root", "")
        ).strip()
        if configured:
            return Path(configured).expanduser().resolve()
    raise ValueError(
        "Database root not configured: pass --root, set BIO_DB_ROOT, "
        f'or define `root = "..."` in {config_path}'
    )


def select_entries(
    entries: Sequence[DatabaseEntry],
    *,
    stages: Sequence[str] = (),
    names: Sequence[str] = (),
    show_all: bool = False,
    include_optional: bool = False,
) -> list[DatabaseEntry]:
    """Filter catalog entries by name, stage, or all."""
    by_name = {entry.name: entry for entry in entries}
    if names:
        unknown = [name for name in names if name not in by_name]
        if unknown:
            raise ValueError(f"Unknown database name(s): {', '.join(unknown)}")
        return [by_name[name] for name in names]
    if show_all:
        return list(entries)
    if stages:
        known_stages = {stage for entry in entries for stage in entry.stages}
        unknown_stages = [stage for stage in stages if stage not in known_stages]
        if unknown_stages:
            raise ValueError(
                f"Unknown stage(s): {', '.join(unknown_stages)}. "
                f"Available: {', '.join(sorted(known_stages))}"
            )
        wanted = set(stages)
        return [
            entry
            for entry in entries
            if (wanted & set(entry.stages)) and (include_optional or not entry.optional)
        ]
    return [entry for entry in entries if include_optional or not entry.optional]


def _path_size(target: Path) -> int:
    if target.is_file():
        return target.stat().st_size
    if target.is_dir():
        return sum(item.stat().st_size for item in target.rglob("*") if item.is_file())
    return 0


def _is_present(target: Path) -> bool:
    if target.is_file():
        return target.stat().st_size > 0
    if target.is_dir():
        return any(
            item.is_file() and item.stat().st_size > 0 for item in target.rglob("*")
        )
    return False


def inspect_entry(entry: DatabaseEntry, root: Path) -> DatabaseStatus:
    """Check whether all expected files of an entry exist and are non-empty."""
    missing: list[str] = []
    total_size = 0
    for rel in entry.files:
        target = root / rel
        if _is_present(target):
            total_size += _path_size(target)
        else:
            missing.append(rel)
    status = "present" if not missing else "missing"
    return DatabaseStatus(
        name=entry.name,
        version=entry.version,
        status=status,
        optional=entry.optional,
        resolved_path=str(root / entry.path),
        size_bytes=total_size,
        missing_files=tuple(missing),
        url=entry.url,
        install_hint=entry.install_hint,
    )


def _format_size(size_bytes: int) -> str:
    if size_bytes == 0:
        return "-"
    units = ("B", "KB", "MB", "GB", "TB")
    value = float(size_bytes)
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            return f"{value:.1f}{unit}" if unit != "B" else f"{int(value)}B"
        value /= 1024.0
    return f"{size_bytes}B"


def format_table(reports: Sequence[DatabaseStatus]) -> str:
    """Render status rows as a TSV table plus install hints for missing DBs."""
    lines = ["name\tstatus\toptional\tsize\tversion\tpath"]
    lines.extend(
        "\t".join(
            (
                item.name,
                item.status,
                str(item.optional).lower(),
                _format_size(item.size_bytes),
                item.version,
                item.resolved_path,
            )
        )
        for item in reports
    )
    missing = [item for item in reports if item.status != "present"]
    if missing:
        lines.append("")
        lines.append("# Missing databases (install hints):")
        lines.extend(
            f"# {item.name} ({item.url}): {item.install_hint}" for item in missing
        )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root", type=Path, help="Database root directory (overrides BIO_DB_ROOT)"
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG,
        help="Optional TOML file holding root (default: config/databases.toml)",
    )
    parser.add_argument(
        "--catalog", type=Path, default=DEFAULT_CATALOG, help="Path to catalog TOML"
    )
    parser.add_argument(
        "--stage",
        action="append",
        default=[],
        help="Stage ID to check (repeatable, e.g. viromics, viromics-giant-virus)",
    )
    parser.add_argument(
        "--name", action="append", default=[], help="Check named database(s)"
    )
    parser.add_argument(
        "--all", action="store_true", help="Inspect every entry including optional DBs"
    )
    parser.add_argument(
        "--include-optional",
        action="store_true",
        help="Include optional databases when filtering by --stage",
    )
    parser.add_argument(
        "--export", action="store_true", help="Print shell export for BIO_DB_ROOT"
    )
    parser.add_argument(
        "--json", action="store_true", help="Emit structured JSON report"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the database check CLI (0 if required entries exist, else 1)."""
    args = build_parser().parse_args(argv)
    try:
        root = resolve_root(args.root, args.config)
        if args.export:
            print(f"export BIO_DB_ROOT={shlex.quote(str(root))}")
            return 0
        entries = load_catalog(args.catalog)
        selected = select_entries(
            entries,
            stages=args.stage,
            names=args.name,
            show_all=args.all,
            include_optional=args.include_optional,
        )
    except (OSError, ValueError, tomllib.TOMLDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2

    reports = [inspect_entry(entry, root) for entry in selected]
    if args.json:
        payload = {
            "root": str(root),
            "databases": [asdict(item) for item in reports],
            "missing_required": [
                item.name
                for item in reports
                if item.status != "present" and not item.optional
            ],
        }
        print(json.dumps(payload, indent=2))
    else:
        print(format_table(reports))

    missing_required = [
        item
        for item in reports
        if item.status != "present" and (bool(args.name) or not item.optional)
    ]
    return 1 if missing_required else 0


if __name__ == "__main__":
    raise SystemExit(main())
