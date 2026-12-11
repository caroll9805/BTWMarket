"""Payment & e-signature provider abstractions.

No licensed payment provider is integrated yet. BTWMarket never holds funds itself.
Until a provider (bank / licensed PSP) is contracted, the only supported flow is
MANUAL BANK TRANSFER: the buyer pays the supplier (or the licensed partner) directly per the contract,
uploads proof, and a Finance Administrator confirms against the bank statement. The platform records
this; it never marks a payment as confirmed on its own.
"""
from __future__ import annotations

import hashlib
import hmac
import os
from dataclasses import dataclass
from decimal import Decimal

from .base import Health, IntegrationUnavailable


@dataclass
class PaymentIntent:
    provider: str
    provider_ref: str
    amount: Decimal
    currency: str
    status: str
    redirect_url: str | None = None


class PaymentProvider:
    name = "base"
    supports_split_settlement = False

    def create_intent(self, amount: Decimal, currency: str, idempotency_key: str, metadata: dict) -> PaymentIntent:
        raise IntegrationUnavailable(f"Payment provider '{self.name}' is not integrated")

    def refund(self, provider_ref: str, amount: Decimal, idempotency_key: str):
        raise IntegrationUnavailable(f"Payment provider '{self.name}' does not support refunds here")

    def verify_webhook(self, payload: bytes, signature: str) -> bool:
        return False

    def health(self) -> Health:
        return Health(self.name, False, False, "not integrated")


class ManualBankTransfer(PaymentProvider):
    """Compliant fallback: records instructions; confirmation only by a Finance Administrator."""
    name = "manual_bank_transfer"

    def create_intent(self, amount, currency, idempotency_key, metadata):
        return PaymentIntent(self.name, f"MBT-{idempotency_key}", amount, currency, "awaiting_buyer_transfer")

    def health(self):
        return Health(self.name, True, True, "manual: finance admin confirms each payment")


class HmacWebhookProvider(PaymentProvider):
    """Base for real PSP adapters that sign webhooks with HMAC-SHA256 (most PSPs do)."""
    name = "hmac_psp"

    def __init__(self, secret: str):
        self.secret = secret.encode()

    def verify_webhook(self, payload: bytes, signature: str) -> bool:
        expected = hmac.new(self.secret, payload, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature or "")


def get_payment_provider(name: str | None = None) -> PaymentProvider:
    name = name or os.getenv("PAYMENT_PROVIDER", "manual_bank_transfer")
    if name == "manual_bank_transfer":
        return ManualBankTransfer()
    return PaymentProvider()  # unknown/unintegrated → raises IntegrationUnavailable on use


class SignatureProvider:
    """No e-signature provider integrated. Fallback: both parties upload signed PDFs; admin reviews.
    The platform NEVER generates or applies a signature itself."""
    name = "manual_upload"

    def request_signature(self, document_hash: str, signers: list[dict]):
        raise IntegrationUnavailable("No e-signature provider integrated; use manual signed-PDF upload")

    def health(self):
        return Health(self.name, True, True, "manual signed-PDF upload with admin review")
