"""Tests for the database ID URL converter"""

from unittest import TestCase
from werkzeug.routing import Map

from service.common.converters import DatabaseIdConverter, OutOfRangeId
from service.models.persistent_base import MAX_INTEGER


class TestDatabaseIdConverter(TestCase):
    """Check how route IDs are converted"""

    def setUp(self):
        self.converter = DatabaseIdConverter(Map())

    def test_normal_ids(self):
        """It should convert IDs in range to plain integers"""
        self.assertEqual(self.converter.to_python("42"), 42)
        self.assertEqual(self.converter.to_python(str(MAX_INTEGER)), MAX_INTEGER)
        self.assertEqual(self.converter.to_python("0000000000042"), 42)

    def test_long_ids(self):
        """It should keep the digits of IDs too long for the database"""
        digits = "9" * 5000
        value = self.converter.to_python(digits)
        self.assertIsInstance(value, OutOfRangeId)
        self.assertGreater(value, MAX_INTEGER)
        self.assertEqual(str(value), digits)
        self.assertEqual(f"[{value}]", f"[{digits}]")
        self.assertEqual(repr(value), digits)
        self.assertEqual(f"{value:d}", str(MAX_INTEGER + 1))
