import json
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, FastAPI, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

import service
from reports import router as reports_router
from models import (
    Build, BuildInput, Category, CompatibilityResult, Component, NonEmptyText,
    PartsSelection, PerformanceEstimate, PerformanceRequest,
)


ROOT = Path(__file__).resolve().parent
API_PREFIX = "/api/v1"
contract = json.loads((ROOT / "openapi.json").read_text(encoding="utf-8-sig"))
app = FastAPI(title=contract["info"]["title"], docs_url=None, redoc_url=None)
api = APIRouter(prefix=API_PREFIX)


def openapi_contract() -> dict:
    return contract


app.openapi = openapi_contract


@app.get("/", include_in_schema=False)
def home() -> RedirectResponse:
    return RedirectResponse("/docs")


swagger_assets = ROOT / "swagger"
has_local_swagger = all((swagger_assets / name).is_file() for name in (
    "swagger-ui-bundle.js", "swagger-ui.css", "favicon-32x32.png"
))
if has_local_swagger:
    app.mount("/swagger", StaticFiles(directory=swagger_assets), name="swagger")


@app.get("/docs", include_in_schema=False)
def docs():
    assets = {
        "swagger_js_url": "/swagger/swagger-ui-bundle.js",
        "swagger_css_url": "/swagger/swagger-ui.css",
        "swagger_favicon_url": "/swagger/favicon-32x32.png",
    } if has_local_swagger else {}
    return get_swagger_ui_html(
        openapi_url="/openapi.json", title=f"{app.title} — Swagger UI",
        swagger_ui_parameters={"docExpansion": "list", "validatorUrl": None},
        **assets,
    )


@app.exception_handler(service.ServiceError)
async def service_error(_request: Request, error: service.ServiceError) -> JSONResponse:
    return JSONResponse(status_code=error.status, content={"code": error.code, "message": error.message})


@app.exception_handler(RequestValidationError)
async def invalid_request(_request: Request, error: RequestValidationError) -> JSONResponse:
    fields = ", ".join(sorted({".".join(map(str, issue["loc"])) for issue in error.errors()}))
    return JSONResponse(
        status_code=400,
        content={"code": "INVALID_REQUEST", "message": f"Проверьте поля запроса: {fields}."},
    )


@api.get("/components", operation_id="listComponents")
def list_components(
    category: Category | None = None, search: Annotated[NonEmptyText | None, Query()] = None,
) -> tuple[Component, ...]:
    return service.list_components(category, search)


@api.get("/builds", operation_id="listBuilds", response_model_exclude_none=True)
def list_builds() -> tuple[Build, ...]:
    return service.list_builds()


@api.post("/builds", operation_id="createBuild", status_code=201, response_model_exclude_none=True)
def create_build(payload: BuildInput, response: Response) -> Build:
    build = service.save_build(payload)
    response.headers["Location"] = f"{API_PREFIX}/builds/{build.id}"
    return build


@api.get("/builds/{id}", operation_id="getBuild", response_model_exclude_none=True)
def get_build(id: UUID) -> Build:
    return service.get_build(str(id))


@api.put("/builds/{id}", operation_id="replaceBuild", response_model_exclude_none=True)
def replace_build(id: UUID, payload: BuildInput) -> Build:
    return service.save_build(payload, str(id))


@api.delete("/builds/{id}", operation_id="deleteBuild", status_code=204)
def delete_build(id: UUID) -> Response:
    service.delete_build(str(id))
    return Response(status_code=204)


@api.post("/compatibility-checks", operation_id="checkCompatibility")
def check_compatibility(payload: PartsSelection) -> CompatibilityResult:
    return service.check_compatibility(payload)


@api.post("/performance-estimates", operation_id="estimatePerformance")
def estimate_performance(payload: PerformanceRequest) -> PerformanceEstimate:
    return service.estimate_performance(payload)


app.include_router(api)
app.include_router(reports_router, prefix=API_PREFIX)
