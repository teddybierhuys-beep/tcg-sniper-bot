"""Dutch notation for text the user reads: € 1.234,50 and 12,5."""


def euro(cents: int | None) -> str:
    if cents is None:
        return "onbekend"
    text = f"{abs(cents) / 100:,.2f}".replace(",", "x").replace(".", ",").replace("x", ".")
    return f"{'-' if cents < 0 else ''}€ {text}"


def nl(number: float | int | None) -> str:
    return "onbekend" if number is None else f"{number:g}".replace(".", ",")


STOCK_NL = {"in_stock": "op voorraad", "out_of_stock": "uitverkocht", "preorder": "pre-order", "unknown": "onbekend"}
