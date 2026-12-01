"""Loopback-only experiment API with server-owned provider configuration."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from agentlab.contracts import LabError, ProviderName, Run, RunConfig, StrictModel
from agentlab.evaluation import benchmark
from agentlab.providers import make_provider
from agentlab.runtime import Runtime
from agentlab.storage import DEFAULT_DB, Store, execute_run
from agentlab.tools import default_registry


class Experiment(StrictModel):
    provider: ProviderName = "mock"
    config: RunConfig = Field(default_factory=RunConfig)


class RunRequest(Experiment):
    task: str = Field(min_length=1, max_length=16_000)


class BenchmarkRequest(Experiment):
    suite: Literal["basic"] = "basic"


Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=2**63 - 1)]


def create_app(db_path: Path = DEFAULT_DB, *, allow_model_providers: bool = False) -> FastAPI:
    store = Store(db_path)
    registry = default_registry()
    jobs: dict[str, tuple[Run, asyncio.Task]] = {}
    benchmark_slots = asyncio.Semaphore(1)

    @asynccontextmanager
    async def lifespan(_app):
        try:
            yield
        finally:
            await asyncio.sleep(0)
            tasks = [task for _, task in jobs.values()]
            for task in tasks:
                if not task.cancelling():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    app = FastAPI(title="AgentLab", version="0.1.0", lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def protect_local_writes(request: Request, call_next):
        if request.method in {"POST", "DELETE"}:
            origin = request.headers.get("origin")
            allowed_origin = f"{request.url.scheme}://{request.headers.get('host')}"
            if origin is not None and origin != allowed_origin:
                return JSONResponse({"detail": "Cross-origin changes are disabled"}, status_code=403)
            if request.method == "POST":
                media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                if media_type != "application/json":
                    return JSONResponse({"detail": "Send application/json"}, status_code=415)
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request, _exception):
        # Standard validation responses can echo sensitive request input.
        return JSONResponse({"detail": "Invalid request parameters"}, status_code=422)

    @app.exception_handler(LabError)
    async def lab_error(_request, exc):
        return JSONResponse({"detail": str(exc), "code": exc.code}, status_code=422)

    def make_runtime(name: ProviderName) -> Runtime:
        if name != "mock" and not allow_model_providers:
            raise HTTPException(403, "The server has enabled the mock provider only")
        return Runtime(make_provider(name), registry)

    def find_run(identifier: UUID) -> dict:
        key = str(identifier)
        job = jobs.get(key)
        record = asdict(job[0]) if job else store.get_run(key)
        if record is None:
            raise HTTPException(404, "Run not found")
        return record

    async def work(runtime: Runtime, request: RunRequest, record: Run) -> None:
        try:
            await execute_run(runtime, store, request.task, request.config, record=record)
        finally:
            jobs.pop(record.id, None)

    @app.get("/health")
    async def health():
        return {"status": "ok", "version": app.version}

    @app.post("/runs", status_code=202)
    async def create_run(body: RunRequest):
        if len(jobs) >= 4:
            raise HTTPException(429, "Too many active runs")
        runtime = make_runtime(body.provider)
        run = runtime.prepare(body.task, body.config)
        store.save_run(run)
        jobs[run.id] = (run, asyncio.create_task(work(runtime, body, run)))
        return {"id": run.id, "status": run.status}

    @app.get("/runs")
    async def history(limit: Limit = 20, offset: Offset = 0):
        return store.history(limit, offset)

    @app.get("/runs/{identifier}")
    async def state(identifier: UUID):
        return {key: value for key, value in find_run(identifier).items() if key != "events"}

    @app.get("/runs/{identifier}/trace")
    async def trace(identifier: UUID):
        return find_run(identifier)

    @app.delete("/runs/{identifier}", status_code=202)
    async def cancel(identifier: UUID):
        key = str(identifier)
        find_run(identifier)
        # Give a newly scheduled run a chance to enter the runtime's cancellation handler.
        await asyncio.sleep(0)
        if job := jobs.get(key):
            if not job[1].cancelling():
                job[1].cancel()
            return {"id": key, "status": "cancelling"}
        return {"id": key, "status": find_run(identifier)["status"]}

    @app.post("/benchmarks", status_code=201)
    async def evaluate(body: BenchmarkRequest):
        runtime = make_runtime(body.provider)
        if benchmark_slots.locked():
            raise HTTPException(429, "A benchmark is already running")
        async with benchmark_slots:
            return await benchmark(runtime, store, body.config, body.suite)

    @app.get("/benchmarks")
    async def reports(limit: Limit = 20, offset: Offset = 0):
        return store.reports(limit, offset)

    @app.get("/benchmarks/{identifier}")
    async def report(identifier: UUID):
        value = store.get_report(str(identifier))
        if value is None:
            raise HTTPException(404, "Benchmark report not found")
        return value

    return app
