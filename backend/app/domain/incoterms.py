"""Incoterms 2020 reference: which cost components the SELLER covers in the quoted price.

Anything not covered by the seller must be quoted/estimated separately for a true landed cost.
This is a simplified commercial model, not legal advice; the contract governs.
"""

ALWAYS_BUYER = ["customs_duty", "import_vat", "customs_brokerage", "local_delivery"]
ALL_TRANSPORT = ["origin_transport", "international_freight", "insurance"]

INCOTERMS = {
    "EXW": {"seller_covers": [], "risk_transfer": "At seller's premises, goods made available",
            "explain": "Seller only makes goods available at its premises. Buyer handles export clearance, loading, all transport, insurance and import."},
    "FCA": {"seller_covers": ["origin_transport"], "risk_transfer": "When handed to buyer's carrier at named place",
            "explain": "Seller clears export and hands goods to the buyer's carrier. Buyer pays main freight, insurance and import."},
    "FOB": {"seller_covers": ["origin_transport"], "risk_transfer": "On board the vessel at port of shipment (sea only)",
            "explain": "Sea/inland waterway only. Seller loads on the vessel; buyer pays ocean freight, insurance and import."},
    "CFR": {"seller_covers": ["origin_transport", "international_freight"], "risk_transfer": "On board the vessel at port of shipment",
            "explain": "Seller pays freight to destination port, but risk passes at loading. Buyer should arrange insurance."},
    "CIF": {"seller_covers": ALL_TRANSPORT, "risk_transfer": "On board the vessel at port of shipment",
            "explain": "Like CFR plus seller buys minimum insurance (ICC C). Risk still passes at loading."},
    "CPT": {"seller_covers": ["origin_transport", "international_freight"], "risk_transfer": "When handed to the first carrier",
            "explain": "Any transport mode. Seller pays carriage to destination; risk passes at first carrier."},
    "CIP": {"seller_covers": ALL_TRANSPORT, "risk_transfer": "When handed to the first carrier",
            "explain": "Like CPT plus seller buys higher-level insurance (ICC A)."},
    "DAP": {"seller_covers": ALL_TRANSPORT + ["local_delivery"], "risk_transfer": "At named destination, ready for unloading",
            "explain": "Seller delivers to the named place; buyer handles import clearance, duties and taxes."},
    "DPU": {"seller_covers": ALL_TRANSPORT + ["local_delivery"], "risk_transfer": "At named destination, unloaded",
            "explain": "Seller delivers and unloads at destination; buyer handles import clearance and duties."},
    "DDP": {"seller_covers": ALL_TRANSPORT + ["customs_duty", "import_vat", "customs_brokerage", "local_delivery"],
            "risk_transfer": "At named destination, import-cleared",
            "explain": "Seller bears all costs incl. import duties/taxes. Verify the seller can actually act as importer in Uzbekistan."},
}


def components_buyer_pays(incoterm: str) -> list[str]:
    term = INCOTERMS[incoterm.upper()]
    candidates = ALL_TRANSPORT + ALWAYS_BUYER
    # insurance is not mandatory for landed cost under terms where buyer bears it — still flag it
    return ["product"] + [c for c in candidates if c not in term["seller_covers"]]


def explain(incoterm: str) -> dict:
    t = INCOTERMS[incoterm.upper()]
    return {"incoterm": incoterm.upper(), **t, "buyer_must_arrange": components_buyer_pays(incoterm)[1:]}
