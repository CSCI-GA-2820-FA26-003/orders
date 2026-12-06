"""
Item Model

An Item is a single line of an Order: a product, how many, and at what price
"""

import logging
from decimal import Decimal, InvalidOperation
from .persistent_base import db, PersistentBase, DataValidationError

logger = logging.getLogger("flask.app")

MIN_QUANTITY = 1
MAX_QUANTITY = 999
MAX_PRICE = Decimal("99999999.99")  # largest value that fits in Numeric(10, 2)
MIN_INTEGER = -(2**31)
MAX_INTEGER = 2**31 - 1  # db.Integer is a signed 32-bit PostgreSQL integer


######################################################################
#  I T E M   M O D E L
######################################################################
class Item(db.Model, PersistentBase):
    """
    Class that represents an Item
    """

    # Table Schema
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(
        db.Integer, db.ForeignKey("order.id", ondelete="CASCADE"), nullable=False
    )
    product_id = db.Column(db.Integer, nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    unit_price = db.Column(db.Numeric(10, 2), nullable=False)

    # Enforce the business rules in the database too, not only in deserialize()
    __table_args__ = (
        db.CheckConstraint(
            f"quantity >= {MIN_QUANTITY} AND quantity <= {MAX_QUANTITY}",
            name="item_quantity_range",
        ),
        db.CheckConstraint("unit_price >= 0", name="item_unit_price_positive"),
    )

    def __repr__(self):
        return f"<Item product_id=[{self.product_id}] id=[{self.id}] order[{self.order_id}]>"

    @property
    def line_total(self) -> Decimal:
        """The price of this line: quantity x unit_price"""
        return Decimal(self.quantity) * Decimal(self.unit_price)

    def serialize(self) -> dict:
        """Converts an Item into a dictionary"""
        return {
            "id": self.id,
            "order_id": self.order_id,
            "product_id": self.product_id,
            "quantity": self.quantity,
            "unit_price": float(self.unit_price),
            "line_total": float(self.line_total),
        }

    def deserialize(self, data: dict):
        """
        Populates an Item from a dictionary

        All of the data is validated first so that the Item is left
        unchanged if anything is invalid

        Args:
            data (dict): A dictionary containing the resource data
        """
        try:
            product_id = _to_int(data["product_id"], "product_id")
            quantity = _to_int(data["quantity"], "quantity")
            if not MIN_QUANTITY <= quantity <= MAX_QUANTITY:
                raise DataValidationError(
                    f"Invalid Item: quantity must be between {MIN_QUANTITY} and {MAX_QUANTITY}"
                )
            unit_price = _to_price(data["unit_price"])
            # only change the parent Order when one is given
            order_id = self.order_id
            if "order_id" in data and data["order_id"] is not None:
                order_id = _to_int(data["order_id"], "order_id")
        except KeyError as error:
            raise DataValidationError(
                "Invalid Item: missing " + error.args[0]
            ) from error
        except TypeError as error:
            raise DataValidationError(
                "Invalid Item: body of request contained bad or no data "
                + str(error)
            ) from error

        # everything is valid so it is safe to change the Item now
        self.product_id = product_id
        self.quantity = quantity
        self.unit_price = unit_price
        self.order_id = order_id
        return self

    def update_fields(self, data: dict):
        """Updates the mutable fields of an existing Item.

        An item update is intentionally partial: callers may change only the
        quantity and/or unit price. The identity and ownership fields are
        immutable and must not be supplied as part of an update.
        """
        if not isinstance(data, dict):
            raise DataValidationError("Invalid Item: request body must be a JSON object")
        if not data:
            raise DataValidationError("Invalid Item: at least one field must be supplied")

        immutable_fields = {"id", "order_id", "product_id"}
        invalid_fields = immutable_fields.intersection(data)
        if invalid_fields:
            fields = ", ".join(sorted(invalid_fields))
            raise DataValidationError(f"Invalid Item: fields cannot be updated: {fields}")

        mutable_fields = {"quantity", "unit_price"}
        unknown_fields = set(data) - mutable_fields
        if unknown_fields:
            fields = ", ".join(sorted(unknown_fields))
            raise DataValidationError(f"Invalid Item: unknown fields: {fields}")

        try:
            quantity = self.quantity
            unit_price = self.unit_price
            if "quantity" in data:
                quantity = _to_int(data["quantity"], "quantity")
                if not MIN_QUANTITY <= quantity <= MAX_QUANTITY:
                    raise DataValidationError(
                        f"Invalid Item: quantity must be between {MIN_QUANTITY} and {MAX_QUANTITY}"
                    )
            if "unit_price" in data:
                unit_price = _to_price(data["unit_price"])
        except TypeError as error:
            raise DataValidationError(
                "Invalid Item: body of request contained bad or no data " + str(error)
            ) from error

        self.quantity = quantity
        self.unit_price = unit_price
        return self


######################################################################
#  H E L P E R   F U N C T I O N S
######################################################################
def _to_int(value, field: str) -> int:
    """Validate an integer before it reaches a database integer column."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise DataValidationError(f"Invalid type for {field}: {type(value).__name__}")
    if not MIN_INTEGER <= value <= MAX_INTEGER:
        raise DataValidationError(f"{field} is out of range")
    return value


def _to_price(value) -> Decimal:
    """Converts a number or numeric string into a valid Decimal price

    The price must be between 0 and MAX_PRICE with at most 2 decimal places
    so that it is stored in Numeric(10, 2) without being changed
    """
    if isinstance(value, bool):
        raise DataValidationError("Invalid type for unit_price: bool")
    try:
        price = Decimal(str(value))
    except InvalidOperation as error:
        raise DataValidationError(f"Invalid unit_price: {value}") from error
    if not price.is_finite() or price < 0 or price > MAX_PRICE:
        raise DataValidationError(f"Invalid unit_price: {value}")
    if price.as_tuple().exponent < -2:
        raise DataValidationError(f"Invalid unit_price: {value} has more than 2 decimal places")
    return price
