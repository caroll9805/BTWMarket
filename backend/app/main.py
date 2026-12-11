from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api import admin, agent, auth, billing, buyer, deals, execution, marketplace, orders, procurement
from .monitor import api as monitor_api
from .core import settings
from .services import ServiceError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

app = FastAPI(title="BTWMarket API", version="0.8.0")
app.add_middleware(CORSMiddleware, allow_origins=settings().cors_origins, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    return resp


@app.exception_handler(ServiceError)
async def service_error(_: Request, exc: ServiceError):
    return JSONResponse(status_code=exc.status, content={"detail": str(exc)})


for r in (auth.router, procurement.router, procurement.conv_router, procurement.q_router, marketplace.seller, marketplace.catalog, marketplace.me_router, execution.router, admin.router, admin.public,
          monitor_api.router, monitor_api.public, buyer.router,
          billing.router, billing.admin, orders.router, deals.router, agent.router):
    app.include_router(r)
