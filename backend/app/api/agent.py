"""The agent's memory of this buyer, the buyer's standing preferences, and inputs other than text (voice, photo, lists)."""
from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agent import memory
from ..core import get_db
from ..models import tables as T
from ..services import audit
from .deps import Ctx, buyer, buyer_approver

router = APIRouter(prefix="/api/agent", tags=["agent"])


class DefaultLimits(BaseModel):
    allowed_countries: list[str] = Field(default_factory=list)
    max_deposit_percent: Decimal | None = Field(default=None, ge=0, le=100)
    currency: str = Field(default="UZS", pattern="^[A-Z]{3}$")


class PreferencesIO(BaseModel):
    default_limits: DefaultLimits = Field(default_factory=DefaultLimits)
    preferred_suppliers: list[str] = Field(default_factory=list)
    channels: dict[str, bool] = Field(default_factory=lambda: {"web": True, "telegram": True, "email": False})
    quality_notes: str = Field(default="", max_length=500)
    forgotten: list[str] = Field(default_factory=list)


class UsualProduct(BaseModel):
    key: str
    product: str
    deals: int
    orders: int
    last_quantity: int
    unit: str
    city: str | None
    last_cap: str | None
    cap_currency: str | None
    last_price: str | None
    price_currency: str | None
    last_supplier: str | None
    last_supplier_id: str | None
    last_order_at: str | None
    last_deal_id: str
    interval_days: int | None
    next_due: str | None
    due: bool
    repeat_text: str | None


class KnownSupplier(BaseModel):
    id: str
    name: str
    country: str | None
    orders: int
    preferred: bool


class MemoryOut(BaseModel):
    usual: list[UsualProduct]
    reorders: list[UsualProduct]
    preferences: PreferencesIO
    suppliers: list[KnownSupplier]


class ForgetIn(BaseModel):
    key: str = Field(min_length=1, max_length=300)


def _known_suppliers(db: Session, org_id, prefs: memory.Preferences) -> list[KnownSupplier]:
    """Suppliers this buyer has talked to (to pick favourites from), most-ordered first."""
    rows = db.execute(select(T.Supplier, T.SupplierConversation.request_id).join(T.SupplierConversation, T.SupplierConversation.supplier_id == T.Supplier.id)
                      .where(T.SupplierConversation.organization_id == org_id)).all()
    seen: dict[str, dict] = {}
    for s, _rid in rows:
        seen.setdefault(str(s.id), {"id": str(s.id), "name": s.name, "country": s.country, "orders": 0, "preferred": str(s.id) in prefs.preferred_suppliers})
    for q in db.scalars(select(T.Quotation).join(T.ProcurementRequest, T.ProcurementRequest.selected_quotation_id == T.Quotation.id)
                        .where(T.ProcurementRequest.organization_id == org_id)).all():
        if str(q.supplier_id) in seen:
            seen[str(q.supplier_id)]["orders"] += 1
    return [KnownSupplier(**v) for v in sorted(seen.values(), key=lambda v: (-v["preferred"], -v["orders"], v["name"]))]


@router.get("/memory", response_model=MemoryOut)
def get_memory(c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    prefs = memory.Preferences.of(db.get(T.Organization, c.org_id))
    usual = memory.usual_products(db, c.org_id)
    return MemoryOut(usual=usual, reorders=[u for u in usual if u["due"]], preferences=PreferencesIO(**prefs.as_dict()),
                     suppliers=_known_suppliers(db, c.org_id, prefs))


@router.put("/preferences", response_model=PreferencesIO)
def put_preferences(body: PreferencesIO, c: Ctx = Depends(buyer_approver), db: Session = Depends(get_db)):
    """Standing rules the agent applies to every new deal. Owners, admins and approvers only: they change limits."""
    org = db.get(T.Organization, c.org_id)
    data = body.model_dump(mode="json")
    data["default_limits"]["allowed_countries"] = sorted({x.upper()[:2] for x in data["default_limits"]["allowed_countries"] if x.strip()})
    org.preferences = data
    audit(db, "agent.preferences", "organization", org.id, c.org_id, c.user.id, data=data)
    db.commit()
    return PreferencesIO(**memory.Preferences.of(org).as_dict())


@router.post("/memory/forget", response_model=PreferencesIO)
def forget(body: ForgetIn, c: Ctx = Depends(buyer), db: Session = Depends(get_db)):
    """Stop suggesting this product (the deals themselves stay in the history)."""
    org = db.get(T.Organization, c.org_id)
    p = memory.Preferences.of(org)
    if body.key not in p.forgotten:
        p.forgotten.append(body.key)
    org.preferences = p.as_dict()
    db.commit()
    return PreferencesIO(**p.as_dict())


# ---------------- voice, photo, lists ----------------
class TranscriptOut(BaseModel):
    text: str
    language: str | None = None
    provider: str


class ExtractOut(BaseModel):
    kind: str  # "list" | "photo"
    text: str | None = None  # a request sentence for the composer (photo)
    items: list[str] = Field(default_factory=list)  # one request per row (Excel/CSV)
    provider: str | None = None


MAX_UPLOAD = 10 * 1024 * 1024


async def _read(file: UploadFile) -> bytes:
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "File is larger than 10 MB")
    if not data:
        raise HTTPException(400, "Empty file")
    return data


@router.post("/transcribe", response_model=TranscriptOut)
async def transcribe(file: UploadFile, language: str | None = None, c: Ctx = Depends(buyer)):
    from ..integrations.base import IntegrationUnavailable
    from ..integrations.speech import get_stt

    data = await _read(file)
    try:
        stt = get_stt()
        text = stt.transcribe(data, file.filename or "voice.webm", language)
    except IntegrationUnavailable as e:
        raise HTTPException(503, str(e)) from e
    return TranscriptOut(text=text, language=language, provider=stt.name)


@router.post("/extract", response_model=ExtractOut)
async def extract(file: UploadFile, language: str = "uz", c: Ctx = Depends(buyer)):
    """An Excel/CSV purchase list → one request per row; a photo of a product or invoice → a request sentence."""
    from ..agent.files import is_spreadsheet, rows_to_requests
    from ..integrations.base import IntegrationUnavailable
    from ..integrations.vision import get_vision

    data = await _read(file)
    name = file.filename or "upload"
    if is_spreadsheet(name, file.content_type):
        items = rows_to_requests(data, name, language)
        if not items:
            raise HTTPException(422, "No product rows found in this file")
        return ExtractOut(kind="list", items=items[:50])
    if not (file.content_type or "").startswith("image/"):
        raise HTTPException(415, "Send a photo (JPG/PNG) or an Excel/CSV list")
    try:
        v = get_vision()
        text = v.describe_purchase(data, file.content_type or "image/jpeg", language)
    except IntegrationUnavailable as e:
        raise HTTPException(503, str(e)) from e
    return ExtractOut(kind="photo", text=text, provider=v.name)
