import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path


DATABASE = Path(__file__).with_name("pc_builder.sqlite3")


@dataclass(frozen=True)
class ComponentRow:
    id: str
    category: str
    name: str
    specs: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class BuildRow:
    id: str
    name: str
    parts: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class BenchmarkRow:
    game: str
    resolution: str
    preset: str
    average: float
    minimum: float
    maximum: float


@contextmanager
def transaction(*, write: bool = False) -> Iterator[sqlite3.Connection]:
    db = sqlite3.connect(DATABASE.as_uri() + "?mode=rw", uri=True)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        with db:
            yield db
    finally:
        db.close()


def components(
    db: sqlite3.Connection,
    category: str | None = None,
    *, ids: tuple[str, ...] | None = None,
) -> tuple[ComponentRow, ...]:
    sql = """
        SELECT c.id, c.category_code, c.name, s.spec_key, s.spec_value
        FROM components AS c
        LEFT JOIN component_specs AS s ON s.component_id = c.id
        WHERE (? IS NULL OR c.category_code = ?)
    """
    parameters = (category, category)
    if ids is not None:
        if not ids:
            return ()
        sql += " AND c.id IN (" + ", ".join("?" for _ in ids) + ")"
        parameters += ids
    sql += " ORDER BY c.category_code, c.name, c.id, s.spec_key"
    rows = db.execute(sql, parameters)
    result = []
    for (part_id, part_category, name), group in groupby(rows, lambda row: tuple(row)[:3]):
        specs = tuple(
            (row["spec_key"], row["spec_value"])
            for row in group if row["spec_key"] is not None
        )
        result.append(ComponentRow(part_id, part_category, name, specs))
    return tuple(result)


def builds(db: sqlite3.Connection, build_id: str | None = None) -> tuple[BuildRow, ...]:
    rows = db.execute(
        """
        SELECT b.id, b.name, p.category_code, p.component_id
        FROM builds AS b LEFT JOIN build_parts AS p ON p.build_id = b.id
        WHERE (? IS NULL OR b.id = ?)
        ORDER BY b.name, b.id, p.category_code
        """,
        (build_id, build_id),
    )
    result = []
    for (row_id, name), group in groupby(rows, lambda row: (row["id"], row["name"])):
        parts = tuple(
            (row["category_code"], row["component_id"])
            for row in group if row["category_code"] is not None
        )
        result.append(BuildRow(row_id, name, parts))
    return tuple(result)


def save_build(db: sqlite3.Connection, build: BuildRow, *, create: bool) -> bool:
    if create:
        db.execute("INSERT INTO builds (id, name) VALUES (?, ?)", (build.id, build.name))
    else:
        updated = db.execute("UPDATE builds SET name = ? WHERE id = ?", (build.name, build.id))
        if updated.rowcount == 0:
            return False
        db.execute("DELETE FROM build_parts WHERE build_id = ?", (build.id,))
    db.executemany(
        "INSERT INTO build_parts (build_id, category_code, component_id) VALUES (?, ?, ?)",
        ((build.id, category, part_id) for category, part_id in build.parts),
    )
    return True


def delete_build(db: sqlite3.Connection, build_id: str) -> bool:
    return db.execute("DELETE FROM builds WHERE id = ?", (build_id,)).rowcount == 1


def benchmark_summary(
    db: sqlite3.Connection,
    cpu_id: str,
    graphics_id: str,
    graphics_category: str,
    game: str,
    resolution: str,
    preset: str,
) -> tuple[float, float, float] | None:
    rows = db.execute(
        """
        SELECT AVG(average_fps), MIN(average_fps), MAX(average_fps)
        FROM benchmark_samples
        WHERE cpu_id = ? AND graphics_id = ? AND graphics_category = ?
          AND game = ? COLLATE NOCASE AND resolution = ? AND preset = ?
        """,
        (cpu_id, graphics_id, graphics_category, game, resolution, preset),
    )
    average, minimum, maximum = rows.fetchone()
    return None if average is None else (average, minimum, maximum)


def benchmark_summaries(
    db: sqlite3.Connection, cpu_id: str, graphics_id: str, graphics_category: str,
) -> tuple[BenchmarkRow, ...]:
    rows = db.execute(
        """
        SELECT MIN(game), resolution, preset,
               AVG(average_fps), MIN(average_fps), MAX(average_fps)
        FROM benchmark_samples
        WHERE cpu_id = ? AND graphics_id = ? AND graphics_category = ?
        GROUP BY game COLLATE NOCASE, resolution, preset
        ORDER BY MIN(game) COLLATE NOCASE, resolution, preset
        """,
        (cpu_id, graphics_id, graphics_category),
    )
    return tuple(BenchmarkRow(*row) for row in rows)
