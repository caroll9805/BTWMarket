"""Supplier Communication Agent — RFQ generation (deterministic template, buyer data redacted)."""
from __future__ import annotations

from ..domain.specs import ProcurementBrief

REQUEST_ITEMS = {
    "en": ["Unit price and currency", "Total price", "Minimum order quantity (MOQ)", "Available quantity / stock",
           "Production lead time", "Shipping options and Incoterms (e.g. EXW, FOB, DAP, DDP)", "Shipping cost to destination",
           "Estimated delivery date to destination", "Product specifications and images", "Payment terms",
           "Packaging details", "Available certificates", "Company information (registered name, registration number, address)",
           "Quotation validity period"],
    "ru": ["Цена за единицу и валюта", "Общая стоимость", "Минимальный объём заказа (MOQ)", "Доступное количество / наличие",
           "Срок производства", "Варианты доставки и Инкотермс (EXW, FOB, DAP, DDP)", "Стоимость доставки до места назначения",
           "Ожидаемая дата доставки", "Характеристики и фото товара", "Условия оплаты", "Упаковка", "Имеющиеся сертификаты",
           "Информация о компании (юр. название, рег. номер, адрес)", "Срок действия предложения"],
}

COUNTRY_NAMES = {"UZ": "Uzbekistan"}


def generate_rfq(brief: ProcurementBrief, rfq_ref: str, language: str = "en", sender_name: str = "BTWMarket procurement team") -> dict:
    lang = language if language in REQUEST_ITEMS else "en"
    dest = f"{brief.destination_city or '[city to be confirmed]'}, {COUNTRY_NAMES.get(brief.destination_country, brief.destination_country)}"
    spec_lines = [f"- {a.key.replace('_', ' ').capitalize()}: {a.value}{(' ' + a.unit) if a.unit and a.type == 'number' else ''}"
                  for a in brief.attributes]
    if brief.customization:
        spec_lines.append(f"- Customization: {brief.customization}")
    if brief.packaging:
        spec_lines.append(f"- Packaging: {brief.packaging}")
    if brief.certifications:
        spec_lines.append(f"- Required certifications: {', '.join(brief.certifications)}")
    items = "\n".join(f"{i}. {x}" for i, x in enumerate(REQUEST_ITEMS[lang], 1))
    if lang == "ru":
        subject = f"Запрос коммерческого предложения [{rfq_ref}] — {brief.quantity} {brief.quantity_unit} {brief.product}"
        body = (f"Здравствуйте,\n\nМы ищем поставщика для следующего заказа:\n\nТовар: {brief.product}\nКоличество: {brief.quantity} {brief.quantity_unit}\n"
                + "\n".join(spec_lines) + f"\n- Доставка: {dest}\n" + (f"- Требуемая дата прибытия: {brief.required_arrival}\n" if brief.required_arrival else "")
                + f"\nПросим указать:\n{items}\n\nТакже подтвердите, являетесь ли вы производителем или дистрибьютором.\n"
                "Данный запрос не является заказом или обязательством о покупке.\n\nС уважением,\n" + sender_name)
    else:
        subject = f"Request for Quotation [{rfq_ref}] — {brief.quantity} {brief.quantity_unit} {brief.product}"
        body = (f"Dear Supplier,\n\nWe are sourcing the following on behalf of a business buyer:\n\nProduct: {brief.product}\nQuantity: {brief.quantity} {brief.quantity_unit}\n"
                + "\n".join(spec_lines) + f"\n- Delivery to: {dest}\n" + (f"- Required arrival by: {brief.required_arrival}\n" if brief.required_arrival else "")
                + f"\nPlease provide:\n{items}\n\nPlease also confirm whether you are the actual manufacturer or a distributor.\n"
                "This request is not a purchase order or a commitment to buy.\n\nBest regards,\n" + sender_name)
    # Budget/target price are intentionally NEVER included.
    return {"subject": subject, "body": body, "language": lang, "reference": rfq_ref}
