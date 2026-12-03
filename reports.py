from uuid import UUID

from fastapi import APIRouter, Response

import repository
import service
from report_pdf import render_build_pdf


router = APIRouter()


def build_report(build_id: str) -> bytes:
    with repository.transaction() as db:
        build = service.find_build(db, build_id)
        components = service.load_selection(db, build.parts)
        compatibility = service.check_components(components)
        benchmarks = ()
        if compatibility.status == "compatible":
            parts = dict(build.parts)
            cpu_id = parts["cpu"]
            graphics_id = parts.get("gpu", cpu_id)
            graphics_category = "gpu" if "gpu" in parts else "cpu"
            benchmarks = repository.benchmark_summaries(
                db, cpu_id, graphics_id, graphics_category,
            )
    return render_build_pdf(build, components, compatibility, benchmarks)


@router.get("/builds/{id}/report", operation_id="downloadBuildReport")
def download_build_report(id: UUID) -> Response:
    return Response(
        content=build_report(str(id)),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="build-{id}.pdf"',
            "Cache-Control": "no-store",
        },
    )
