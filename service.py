import sqlite3
from uuid import uuid4

import repository
from models import (
    Build, BuildInput, Category, CompatibilityIssue, CompatibilityResult,
    Component, PartsSelection, PerformanceEstimate, PerformanceRequest, selection_items,
)


class ServiceError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def build_not_found() -> ServiceError:
    return ServiceError(404, "BUILD_NOT_FOUND", "Сборка не найдена.")


def component_dto(row: repository.ComponentRow) -> Component:
    return Component(
        id=row.id, category=row.category, name=row.name, specifications=dict(row.specs)
    )


def build_dto(row: repository.BuildRow) -> Build:
    parts = PartsSelection(**{f"{category}Id": part_id for category, part_id in row.parts})
    return Build(id=row.id, name=row.name, parts=parts)


def list_components(category: Category | None, search: str | None) -> tuple[Component, ...]:
    needle = search.casefold() if search else ""
    with repository.transaction() as db:
        rows = repository.components(db, category)
    return tuple(component_dto(row) for row in rows if needle in row.name.casefold())


def list_builds() -> tuple[Build, ...]:
    with repository.transaction() as db:
        return tuple(build_dto(row) for row in repository.builds(db))


def find_build(db: sqlite3.Connection, build_id: str) -> repository.BuildRow:
    matches = repository.builds(db, build_id)
    if not matches:
        raise build_not_found()
    return matches[0]


def get_build(build_id: str) -> Build:
    with repository.transaction() as db:
        return build_dto(find_build(db, build_id))


def load_selection(
    db: sqlite3.Connection, parts: tuple[tuple[str, str], ...]
) -> tuple[repository.ComponentRow, ...]:
    by_id = {row.id: row for row in repository.components(db, ids=tuple(p[1] for p in parts))}
    result = []
    for category, part_id in parts:
        row = by_id.get(part_id)
        if row is None:
            raise ServiceError(404, "COMPONENT_NOT_FOUND", f"Деталь {part_id} не найдена.")
        if row.category != category:
            raise ServiceError(
                400, "INVALID_REQUEST", f"Деталь «{row.name}» не подходит для категории {category}."
            )
        result.append(row)
    return tuple(result)


def save_build(value: BuildInput, build_id: str | None = None) -> Build:
    create = build_id is None
    row = repository.BuildRow(build_id or str(uuid4()), value.name, selection_items(value.parts))
    with repository.transaction(write=True) as db:
        if not create:
            find_build(db, row.id)
        load_selection(db, row.parts)
        repository.save_build(db, row, create=create)
        return build_dto(row)


def delete_build(build_id: str) -> None:
    with repository.transaction(write=True) as db:
        if not repository.delete_build(db, build_id):
            raise build_not_found()


def compare_specs(
    first: str | None, second: str | None, check: str
) -> CompatibilityIssue | None:
    if first is None or second is None:
        return CompatibilityIssue(severity="warning", message=f"{check}: не хватает характеристик.")
    if first.casefold() != second.casefold():
        return CompatibilityIssue(severity="error", message=f"{check}: {first} и {second} не совпадают.")
    return None


def check_gpu_length(gpu: dict[str, str], case: dict[str, str]) -> CompatibilityIssue | None:
    try:
        length = int(gpu["length_mm"])
        maximum = int(case["max_gpu_length_mm"])
        if length <= 0 or maximum <= 0:
            raise ValueError
    except (KeyError, ValueError):
        return CompatibilityIssue(severity="warning", message="Не хватает данных о длине видеокарты или допустимом размере в корпусе.")
    if length > maximum:
        return CompatibilityIssue(
            severity="error",
            message=f"Видеокарта длиной {length} мм не помещается в корпус (максимум {maximum} мм).",
        )
    return None


def check_components(rows: tuple[repository.ComponentRow, ...]) -> CompatibilityResult:
    specs = {row.category: dict(row.specs) for row in rows}
    checks = [
        compare_specs(specs["cpu"].get("socket"), specs["motherboard"].get("socket"), "Сокеты процессора и платы"),
        compare_specs(specs["ram"].get("memory_type"), specs["motherboard"].get("memory_type"), "Типы памяти и поддержки платы"),
    ]
    if "cooler" in specs:
        checks.append(compare_specs(specs["cpu"].get("socket"), specs["cooler"].get("socket"), "Сокеты процессора и кулера"))
    if "gpu" in specs:
        checks.append(check_gpu_length(specs["gpu"], specs["case"]))
    issues = tuple(issue for issue in checks if issue is not None)
    if any(issue.severity == "error" for issue in issues):
        return CompatibilityResult(status="incompatible", issues=issues)
    return CompatibilityResult(status="undetermined" if issues else "compatible", issues=issues)


def check_compatibility(parts: PartsSelection) -> CompatibilityResult:
    with repository.transaction() as db:
        return check_components(load_selection(db, selection_items(parts)))


def estimate_performance(request: PerformanceRequest) -> PerformanceEstimate:
    parts = request.parts
    with repository.transaction() as db:
        result = check_components(load_selection(db, selection_items(parts)))
        if result.status != "compatible":
            raise ServiceError(422, "ESTIMATE_UNAVAILABLE", "Проверка совместимости не пройдена.")
        summary = repository.benchmark_summary(
            db, str(parts.cpuId), str(parts.gpuId or parts.cpuId),
            "gpu" if parts.gpuId else "cpu", request.game, request.resolution, request.preset,
        )
    if summary is None:
        raise ServiceError(422, "ESTIMATE_UNAVAILABLE", "Для выбранной конфигурации и настроек нет замеров FPS.")
    average, minimum, maximum = summary
    return PerformanceEstimate(averageFps=average, minEstimatedFps=minimum, maxEstimatedFps=maximum)
