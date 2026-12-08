"""URL converter for database IDs in route paths."""

from werkzeug.routing import IntegerConverter

from service.models.persistent_base import MAX_INTEGER

# MAX_INTEGER has 10 digits, so any ID with more significant digits is out of range.
MAX_ID_DIGITS = len(str(MAX_INTEGER))


class OutOfRangeId(int):
    """An ID too long to convert, which compares as just past the column range.

    Python refuses to convert digit strings longer than 4300 characters, so the
    original digits are kept for messages and logs.
    """

    def __new__(cls, digits):
        value = super().__new__(cls, MAX_INTEGER + 1)
        value.digits = digits
        return value

    def __str__(self):
        return self.digits

    __repr__ = __str__

    def __format__(self, format_spec):
        return self.digits if not format_spec else super().__format__(format_spec)


class DatabaseIdConverter(IntegerConverter):
    """Matches <int:...> like Flask does, without failing on very long IDs."""

    def to_python(self, value):
        if len(value.lstrip("0")) > MAX_ID_DIGITS:
            return OutOfRangeId(value)
        return super().to_python(value)
