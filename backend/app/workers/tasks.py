"""Celery worker: inbound email polling, FX refresh, workflow timeouts. Persistent state lives in PostgreSQL,
so a restart simply resumes from workflow_instances."""
from __future__ import annotations

import os
import re
from datetime import datetime, timedelta, timezone

from celery import Celery
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core import engine
from ..integrations.base import IntegrationUnavailable
from ..integrations.fx import CbuRates
from ..integrations.messaging import EmailChannel
from ..models import tables as T

celery = Celery("btwmarket", broker=os.getenv("REDIS_URL", "redis://redis:6379/0"), backend=os.getenv("REDIS_URL", "redis://redis:6379/0"))
celery.conf.task_acks_late = True
celery.conf.beat_schedule = {
    "poll-inbox": {"task": "app.workers.tasks.poll_inbox", "schedule": 120.0},
    "refresh-fx": {"task": "app.workers.tasks.refresh_fx", "schedule": 6 * 3600.0},
    "workflow-watchdog": {"task": "app.workers.tasks.workflow_watchdog", "schedule": 900.0},
    "negotiation-followups": {"task": "app.workers.tasks.negotiation_followups", "schedule": 1800.0},
    "monitor-refresh": {"task": "app.workers.tasks.monitor_refresh", "schedule": float(os.getenv("MONITOR_REFRESH_SECONDS", "21600"))},
}

THREAD_RE = re.compile(r"\[(RFQ-[0-9A-F]{8}-[0-9A-F]{6})\]")


@celery.task(bind=True, max_retries=5, default_retry_delay=60)
def poll_inbox(self):
    from ..api.procurement import ingest_inbound
    try:
        mails = EmailChannel().fetch_unseen()
    except IntegrationUnavailable:
        return "inbound email not configured"
    except Exception as exc:
        raise self.retry(exc=exc)
    n, used = 0, []
    with Session(engine()) as db:
        for m in mails:
            conv = match_conversation(db, m)
            if not conv:
                continue  # not a supplier reply: stays unread in the mailbox, untouched
            used.append(m["uid"])
            if ingest_inbound(db, conv, m["body"], m.get("subject") or "", m.get("message_id")):
                n += 1
        db.commit()
    try:
        EmailChannel().mark_seen([u for u in used if u])
    except Exception:  # noqa: BLE001 — ingestion is idempotent by Message-ID, so a re-read next time is harmless
        pass
    return f"ingested {n}"


def match_conversation(db, m: dict):
    """A reply belongs to a deal by its [RFQ-…] tag, or by In-Reply-To/References pointing at a message we sent."""
    mt = THREAD_RE.search(m.get("subject") or "") or THREAD_RE.search((m.get("body") or "")[:20000])
    if mt:
        return db.scalar(select(T.SupplierConversation).where(T.SupplierConversation.thread_ref == mt.group(1)))
    for mid in [m.get("in_reply_to"), *(m.get("references") or "").split()]:
        if not mid:
            continue
        prev = db.scalar(select(T.CommunicationMessage).where(T.CommunicationMessage.external_id == mid.strip()))
        if prev:
            return db.get(T.SupplierConversation, prev.conversation_id)
    return None


@celery.task(bind=True, max_retries=3, default_retry_delay=600)
def refresh_fx(self):
    try:
        rates = CbuRates().fetch()
    except Exception as exc:
        raise self.retry(exc=exc)
    with Session(engine()) as db:
        for r in rates:
            exists = db.scalar(select(T.ExchangeRateRow).where(T.ExchangeRateRow.base == r.base, T.ExchangeRateRow.quote == r.quote,
                                                               T.ExchangeRateRow.as_of == r.as_of, T.ExchangeRateRow.source == r.source))
            if not exists:
                db.add(T.ExchangeRateRow(base=r.base, quote=r.quote, rate=r.rate, source=r.source, as_of=r.as_of))
        db.commit()


WAITING_STATES = {"supplier_contacted": 5, "negotiation": 4, "awaiting_signature": 7, "awaiting_payment": 7}


@celery.task
def workflow_watchdog():
    """Escalate stalled workflows (no event for N days) to the buyer via notifications."""
    now = datetime.now(timezone.utc)
    with Session(engine()) as db:
        for wf in db.scalars(select(T.WorkflowInstance).where(T.WorkflowInstance.state.in_(WAITING_STATES))).all():
            limit = timedelta(days=WAITING_STATES[wf.state])
            if wf.updated_at and now - wf.updated_at > limit:
                db.add(T.Notification(organization_id=wf.organization_id, kind="workflow_stalled",
                                      text=f"Procurement {wf.request_id} has been in '{wf.state}' for over {limit.days} days."))
                wf.updated_at = now
        db.commit()


@celery.task
def negotiation_followups():
    """Polite reminders to silent suppliers, within each procurement's agent permissions."""
    from ..negotiation_service import send_followups
    with Session(engine()) as db:
        n = send_followups(db)
        db.commit()
    return f"followups sent: {n}"


@celery.task(bind=True, max_retries=2, default_retry_delay=900)
def monitor_refresh(self):
    """BTWMarket Monitor: collect from enabled sources, rebuild aggregates, detect, alert."""
    from ..monitor.seed import refresh
    with Session(engine()) as db:
        run = refresh(db)
        db.commit()
        return {"status": run.status, "stats": run.stats} if run else "skipped"


@celery.task(bind=True, max_retries=3, default_retry_delay=5)
def agent_step(self, step: str, deal_id: str, **kw):
    """One orchestrator step for an agent deal (see app/agent/orchestrator.py)."""
    from ..agent.orchestrator import run_step
    try:
        run_step(step, deal_id, **kw)
    except Exception as exc:
        raise self.retry(exc=exc)
