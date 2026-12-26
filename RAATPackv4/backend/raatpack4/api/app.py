"""The version 4 server: the program's data under /api, and the screens."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .. import __version__, config
from ..engine.io.templates import TemplateLibrary
from ..library.errors import LibraryError, NotFound
from ..library.store import Library
from . import compare, dm, mixes, reports, runs, samples, search, settings, templates

HERE = ["127.0.0.1", "localhost"]


def create_app(data_folder: Optional[Path] = None, screens: Path = config.SCREENS) -> FastAPI:
    @asynccontextmanager
    async def running(app: FastAPI):
        # Nothing is written until the program really starts, so importing this file is harmless.
        app.state.data_folder = data_folder or config.data_folder()
        app.state.library = Library(app.state.data_folder)
        app.state.templates = TemplateLibrary(config.TEMPLATES, app.state.data_folder / "templates")
        yield

    app = FastAPI(title="RAAT-Pack 4", version=__version__, lifespan=running)
    # Only pages on this computer may talk to the program. A website open in another tab may not.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=HERE)

    @app.middleware("http")
    async def only_our_screens(request: Request, answer):
        """A browser says which website a request comes from. Without this, any website could send a file to the program."""
        origin = request.headers.get("origin")
        if origin is not None and urlsplit(origin).hostname not in HERE:
            return JSONResponse({"detail": "Only RAAT-Pack's own screens may do this."}, status_code=403)
        return await answer(request)

    @app.get("/api/health")
    def health():
        return {"ok": True, "app": "RAAT-Pack 4", "version": __version__}       # the launcher looks for this name

    @app.exception_handler(LibraryError)
    def explain(request: Request, error: LibraryError):
        return JSONResponse({"detail": str(error)}, status_code=404 if isinstance(error, NotFound) else 400)

    app.include_router(mixes.router, prefix="/api")
    app.include_router(search.router, prefix="/api")
    app.include_router(samples.router, prefix="/api")
    app.include_router(runs.router, prefix="/api")
    app.include_router(compare.router, prefix="/api")
    app.include_router(dm.router, prefix="/api")
    app.include_router(reports.router, prefix="/api")
    app.include_router(templates.router, prefix="/api")
    app.include_router(settings.router, prefix="/api")

    if (screens / "index.html").exists():
        app.mount("/", StaticFiles(directory=screens, html=True), name="screens")
    else:
        @app.get("/")
        def not_built():
            return {"app": "RAAT-Pack 4", "status": "The screens have not been built yet.",
                    "fix": "In RAATPackv4/frontend, run: npm ci && npm run build"}
    return app


app = create_app()
