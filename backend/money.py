"""Money: Decimal in code, whole cents in the database, a JSON number on the wire."""

from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated

from pydantic import AfterValidator, PlainSerializer, WithJsonSchema

CENT = Decimal("0.01")


def to_dollars(amount: Decimal) -> Decimal:
    """Round an amount in dollars to whole cents."""
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


Money = Annotated[
    Decimal,
    AfterValidator(to_dollars),
    PlainSerializer(float, return_type=float, when_used="json"),
    WithJsonSchema({"type": "number"}),
]


def to_cents(amount: Decimal) -> int:
    """Turn an amount in dollars into whole cents."""
    return int(to_dollars(amount).scaleb(2))


def from_cents(cents: int) -> Decimal:
    """Turn whole cents into an amount in dollars with two decimals."""
    return Decimal(cents).scaleb(-2)
