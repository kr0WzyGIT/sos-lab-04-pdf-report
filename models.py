from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints


Category = Literal["cpu", "motherboard", "ram", "gpu", "storage", "psu", "case", "cooler"]
Resolution = Literal["1080p", "1440p", "2160p"]
Preset = Literal["low", "medium", "high", "ultra"]
NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
BuildName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class Model(BaseModel):
    model_config = ConfigDict(frozen=True)


class PartsSelection(Model):
    cpuId: UUID
    motherboardId: UUID
    ramId: UUID
    gpuId: UUID | None = None
    storageId: UUID
    psuId: UUID
    caseId: UUID
    coolerId: UUID | None = None


class BuildInput(Model):
    name: BuildName
    parts: PartsSelection


class Build(BuildInput):
    id: UUID


class Component(Model):
    id: UUID
    category: Category
    name: str
    specifications: dict[str, str]


class CompatibilityIssue(Model):
    severity: Literal["error", "warning"]
    message: str


class CompatibilityResult(Model):
    status: Literal["compatible", "incompatible", "undetermined"]
    issues: tuple[CompatibilityIssue, ...]


class PerformanceRequest(Model):
    parts: PartsSelection
    game: NonEmptyText
    resolution: Resolution
    preset: Preset


class PerformanceEstimate(Model):
    averageFps: float
    minEstimatedFps: float
    maxEstimatedFps: float


def selection_items(parts: PartsSelection) -> tuple[tuple[str, str], ...]:
    return tuple(
        (field.removesuffix("Id"), str(part_id))
        for field, part_id in parts.model_dump(exclude_none=True).items()
    )
