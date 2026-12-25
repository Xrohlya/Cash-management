from decimal import Decimal

def money(value: float) -> str:
    amount = Decimal(str(value)).quantize(Decimal("0.01"))
    if amount == 0:
        amount = abs(amount)
    formatted = f"{amount:,.2f}".replace(",", " ").replace(".", ",")
    return formatted[:-3] if formatted.endswith(",00") else formatted
