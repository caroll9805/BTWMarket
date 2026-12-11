"""Exchange-rate providers.

CbuRates: Central Bank of the Republic of Uzbekistan public JSON feed
(https://cbu.uz/uz/arkhiv-kursov-valyut/json/), giving UZS per unit of foreign currency.
Rates are stored in `exchange_rates` with source + timestamp; quotations keep their original currency.
"""
from __future__ import annotations

import json
import urllib.request
from datetime import datetime
from decimal import Decimal

from ..domain.money import ExchangeRate
from .base import Health, with_retries

CBU_URL = "https://cbu.uz/uz/arkhiv-kursov-valyut/json/"


class CbuRates:
    name = "cbu.uz"

    def fetch(self) -> list[ExchangeRate]:
        def call():
            with urllib.request.urlopen(CBU_URL, timeout=20) as r:
                return json.loads(r.read())

        rows = with_retries(call)
        out = []
        for row in rows:
            nominal = Decimal(str(row.get("Nominal", "1")))
            rate = Decimal(str(row["Rate"])) / nominal
            as_of = datetime.strptime(row["Date"], "%d.%m.%Y")
            out.append(ExchangeRate(row["Ccy"], "UZS", rate, self.name, as_of))
        return out

    def health(self):
        try:
            return Health(self.name, True, bool(self.fetch()))
        except Exception as exc:
            return Health(self.name, True, False, str(exc))
