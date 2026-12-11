"""Runs orchestrator steps in the background.

AGENT_RUNNER = celery (default when REDIS_URL is set) | thread (dev without Celery) | inline (tests: run now, ignore delays).
A step never waits for a supplier: it saves state and returns; the supplier's reply enqueues the next step.
"""
from __future__ import annotations

import logging
import os
import threading

log = logging.getLogger("agent.runner")


def mode() -> str:
    m = os.getenv("AGENT_RUNNER")
    if m:
        return m
    return "celery" if os.getenv("REDIS_URL") else "thread"


def pace() -> float:
    """Demo pacing: multiplies simulated supplier reply delays (0 = instant)."""
    try:
        return float(os.getenv("AGENT_DEMO_PACE", "1"))
    except ValueError:
        return 1.0


def enqueue(step: str, deal_id: str, delay: float = 0.0, **kw) -> None:
    from .orchestrator import run_step

    m = mode()
    if m == "inline":
        run_step(step, str(deal_id), **kw)
        return
    if m == "celery":
        try:
            from ..workers.tasks import agent_step
            agent_step.apply_async(args=[step, str(deal_id)], kwargs=kw, countdown=max(0.0, delay))
            return
        except Exception:  # broker down → still make progress in-process
            log.exception("celery enqueue failed; falling back to a thread")
    t = threading.Timer(max(0.0, delay), lambda: _safe(step, str(deal_id), kw))
    t.daemon = True
    t.start()


def _safe(step, deal_id, kw):
    from .orchestrator import run_step
    try:
        run_step(step, deal_id, **kw)
    except Exception:
        log.exception("agent step %s failed for %s", step, deal_id)
