"""
Test cases for Order Model
"""

# pylint: disable=duplicate-code
import os
import logging
from datetime import datetime
from decimal import Decimal
from unittest import TestCase
from unittest.mock import patch
from wsgi import app
from service.models import Order, Item, OrderStatus, OrderStateError, DataValidationError, db
from tests.factories import OrderFactory, ItemFactory

DATABASE_URI = os.getenv(
    "DATABASE_URI", "postgresql+psycopg://postgres:postgres@localhost:5432/testdb"
)


######################################################################
#  O R D E R   M O D E L   T E S T   C A S E S
######################################################################
# pylint: disable=too-many-public-methods
class TestOrder(TestCase):
    """Test Cases for Order Model"""

    @classmethod
    def setUpClass(cls):
        """This runs once before the entire test suite"""
        app.config["TESTING"] = True
        app.config["DEBUG"] = False
        app.config["SQLALCHEMY_DATABASE_URI"] = DATABASE_URI
        app.logger.setLevel(logging.CRITICAL)
        app.app_context().push()

    @classmethod
    def tearDownClass(cls):
        """This runs once after the entire test suite"""
        db.session.close()

    def setUp(self):
        """This runs before each test"""
        db.session.query(Item).delete()  # clean up the last tests
        db.session.query(Order).delete()
        db.session.commit()

    def tearDown(self):
        """This runs after each test"""
        db.session.remove()

    ######################################################################
    #  T E S T   C A S E S
    ######################################################################

    def test_find_by_status(self):
        """It should filter each status without changing Orders or their Items."""
        orders = []
        for order_status in OrderStatus:
            for customer_id in (1, 2):
                order = OrderFactory(status=order_status, customer_id=customer_id)
                ItemFactory(order=order)
                order.create()
                orders.append(order)
        before = {order.id: order.serialize() for order in orders}
        db.session.remove()
        for order_status in OrderStatus:
            with self.subTest(status=order_status):
                found = Order.find_by_status(order_status)
                self.assertEqual(
                    {order.id for order in found},
                    {order_id for order_id, data in before.items() if data["status"] == order_status.name},
                )
                combined = Order.find_by_status(order_status, customer_id=1)
                self.assertEqual(len(combined), 1)
                self.assertEqual(combined[0].customer_id, 1)
        self.assertEqual({order.id: order.serialize() for order in Order.all()}, before)

    def test_find_by_status_no_matches(self):
        """It should return an empty list for a status with no matching Orders."""
        self.assertEqual(Order.find_by_status(OrderStatus.NEW), [])
        OrderFactory(status=OrderStatus.NEW, customer_id=1).create()
        self.assertEqual(Order.find_by_status(OrderStatus.SHIPPED), [])
        self.assertEqual(Order.find_by_status(OrderStatus.NEW, customer_id=2), [])

    def test_create_an_order(self):
        """It should Create an Order and assert that it exists"""
        fake_order = OrderFactory()
        # pylint: disable=unexpected-keyword-arg
        order = Order(customer_id=fake_order.customer_id, status=fake_order.status)
        self.assertIsNotNone(order)
        self.assertEqual(order.id, None)
        self.assertEqual(order.customer_id, fake_order.customer_id)
        self.assertEqual(order.status, fake_order.status)
        self.assertEqual(str(order), f"<Order customer_id=[{fake_order.customer_id}] id=[None]>")

    def test_add_an_order(self):
        """It should Create an Order and add it to the database"""
        orders = Order.all()
        self.assertEqual(orders, [])
        order = OrderFactory()
        order.create()
        # Assert that it was assigned an id and shows up in the database
        self.assertIsNotNone(order.id)
        orders = Order.all()
        self.assertEqual(len(orders), 1)
        # Timestamps are set by the database
        self.assertIsNotNone(orders[0].created_at)
        self.assertIsNotNone(orders[0].updated_at)

    def test_default_status_is_new(self):
        """It should default the status of a new Order to NEW"""
        order = Order(customer_id=1)  # pylint: disable=unexpected-keyword-arg
        order.create()
        found = Order.find(order.id)
        self.assertEqual(found.status, OrderStatus.NEW)

    def test_add_an_order_with_items(self):
        """It should Create an Order with Items and give each a unique id"""
        order = OrderFactory()
        item1 = ItemFactory(order=order)
        item2 = ItemFactory(order=order)
        order.create()
        self.assertIsNotNone(order.id)

        found = Order.find(order.id)
        self.assertEqual(len(found.items), 2)
        self.assertIsNotNone(found.items[0].id)
        self.assertIsNotNone(found.items[1].id)
        self.assertNotEqual(found.items[0].id, found.items[1].id)
        self.assertEqual(found.items[0].order_id, order.id)
        self.assertEqual(found.items[0].product_id, item1.product_id)
        self.assertEqual(found.items[1].product_id, item2.product_id)

    @patch("service.models.db.session.commit")
    def test_add_order_failed(self, exception_mock):
        """It should not Create an Order on database error"""
        exception_mock.side_effect = Exception("database detail [SQL: INSERT INTO order]")
        order = OrderFactory()
        with self.assertRaises(DataValidationError) as caught:
            order.create()
        self.assertEqual(str(caught.exception), "Unable to create record")

    def test_read_an_order(self):
        """It should Read an Order"""
        order = OrderFactory()
        order.create()

        found = Order.find(order.id)
        self.assertEqual(found.id, order.id)
        self.assertEqual(found.customer_id, order.customer_id)
        self.assertEqual(found.status, order.status)
        self.assertEqual(found.items, [])

    def test_read_order_not_found(self):
        """It should return None when an Order is not found"""
        self.assertIsNone(Order.find(0))

    def test_update_an_order(self):
        """It should Update an Order"""
        order = OrderFactory(status=OrderStatus.NEW)
        order.create()
        self.assertIsNotNone(order.id)

        # Fetch it back and change it
        order = Order.find(order.id)
        order.status = OrderStatus.SHIPPED
        order.update()

        # Fetch it back again
        order = Order.find(order.id)
        self.assertEqual(order.status, OrderStatus.SHIPPED)
        self.assertEqual(len(Order.all()), 1)

    def test_update_order_without_id(self):
        """It should not Update an Order that has no id"""
        order = OrderFactory()
        order.id = None
        self.assertRaises(DataValidationError, order.update)

    def test_update_order_failed(self):
        """It should not Update an Order on database error"""
        order = OrderFactory(status=OrderStatus.NEW)
        order.create()
        order.status = OrderStatus.CANCELLED
        with patch("service.models.db.session.commit") as commit_mock:
            commit_mock.side_effect = Exception()
            self.assertRaises(DataValidationError, order.update)
            commit_mock.assert_called_once()
        # the change should have been rolled back
        self.assertEqual(Order.find(order.id).status, OrderStatus.NEW)

    def test_cancel_order_preserves_items_and_other_orders(self):
        """It should persist cancellation while preserving items and other Orders."""
        order = OrderFactory(status=OrderStatus.NEW)
        ItemFactory(order=order)
        ItemFactory(order=order)
        order.create()
        other = OrderFactory(status=OrderStatus.NEW)
        ItemFactory(order=other)
        other.create()
        order_id, other_id = order.id, other.id
        before, other_before = order.serialize(), other.serialize()

        order.cancel()
        db.session.remove()

        saved = Order.find(order_id).serialize()
        self.assertEqual(saved["status"], "CANCELLED")
        for field in ("id", "customer_id", "created_at", "items", "subtotal"):
            self.assertEqual(saved[field], before[field])
        self.assertEqual(Order.find(other_id).serialize(), other_before)

    def test_cancel_empty_order(self):
        """It should cancel an Order that has no Items."""
        order = OrderFactory(status=OrderStatus.NEW)
        order.create()
        order_id = order.id

        order.cancel()
        db.session.remove()

        saved = Order.find(order_id)
        self.assertEqual(saved.status, OrderStatus.CANCELLED)
        self.assertEqual(saved.items, [])
        self.assertEqual(saved.subtotal, Decimal("0.00"))

    def test_cancel_already_cancelled_order(self):
        """It should leave an already cancelled Order unchanged without a commit."""
        order = OrderFactory(status=OrderStatus.CANCELLED)
        order.updated_at = datetime(2020, 1, 1)
        ItemFactory(order=order)
        order.create()
        order_id, before = order.id, order.serialize()

        with patch("service.models.db.session.commit") as commit_mock:
            order.cancel()
            commit_mock.assert_not_called()
        db.session.remove()

        self.assertEqual(Order.find(order_id).serialize(), before)

    def test_cancel_rejects_fulfilled_orders(self):
        """It should preserve shipped and delivered Orders when cancellation fails."""
        for order_status in (OrderStatus.SHIPPED, OrderStatus.DELIVERED):
            with self.subTest(status=order_status):
                order = OrderFactory(status=order_status)
                ItemFactory(order=order)
                order.create()
                order_id, before = order.id, order.serialize()

                with self.assertRaisesRegex(OrderStateError, "cannot be cancelled"):
                    order.cancel()
                db.session.remove()

                self.assertEqual(Order.find(order_id).serialize(), before)

    def test_cancel_rolls_back_on_persistence_failure(self):
        """It should restore the saved Order when cancellation cannot be persisted."""
        order = OrderFactory(status=OrderStatus.NEW)
        ItemFactory(order=order)
        order.create()
        order_id, before = order.id, order.serialize()

        with patch("service.models.db.session.commit", side_effect=Exception("Database unavailable")):
            self.assertRaises(DataValidationError, order.cancel)
        db.session.remove()

        self.assertEqual(Order.find(order_id).serialize(), before)

    def test_delete_an_order(self):
        """It should Delete an Order from the database"""
        order = OrderFactory()
        order.create()
        self.assertEqual(len(Order.all()), 1)
        order.delete()
        self.assertEqual(len(Order.all()), 0)

    def test_delete_order_deletes_items(self):
        """It should Delete the Items of an Order when the Order is deleted"""
        order = OrderFactory()
        ItemFactory(order=order)
        ItemFactory(order=order)
        order.create()
        self.assertEqual(len(Item.all()), 2)

        order.delete()
        self.assertEqual(len(Order.all()), 0)
        self.assertEqual(len(Item.all()), 0)

    def test_delete_order_failed(self):
        """It should not Delete an Order on database error"""
        order = OrderFactory()
        order.create()
        with patch("service.models.db.session.commit") as commit_mock:
            commit_mock.side_effect = Exception()
            self.assertRaises(DataValidationError, order.delete)
            commit_mock.assert_called_once()
        # the Order should still be in the database
        self.assertIsNotNone(Order.find(order.id))

    def test_delete_order_with_unloaded_items_preserves_other_orders(self):
        """It should cascade in PostgreSQL without deleting another Order's Items"""
        order = OrderFactory()
        items = [ItemFactory(order=order), ItemFactory(order=order)]
        order.create()
        order_id = order.id
        item_ids = [item.id for item in items]
        other_order = OrderFactory()
        other_item = ItemFactory(order=other_order)
        other_order.create()
        other_order_id, other_item_id = other_order.id, other_item.id

        # A new session leaves the relationship unloaded, exercising ON DELETE CASCADE.
        db.session.remove()
        order = Order.find(order_id)
        self.assertNotIn("items", order.__dict__)
        order.delete()
        db.session.remove()

        self.assertIsNone(Order.find(order_id))
        for item_id in item_ids:
            self.assertIsNone(Item.find(item_id))
        self.assertEqual([order.id for order in Order.all()], [other_order_id])
        self.assertEqual([item.id for item in Item.all()], [other_item_id])
        self.assertEqual(Item.find(other_item_id).order_id, other_order_id)

    def test_list_all_orders(self):
        """It should List all Orders in the database"""
        self.assertEqual(Order.all(), [])
        for order in OrderFactory.create_batch(5):
            order.create()
        self.assertEqual(len(Order.all()), 5)

    def test_find_by_customer_id(self):
        """It should Find Orders by customer_id"""
        orders = OrderFactory.create_batch(3, customer_id=1)
        orders.append(OrderFactory(customer_id=2))
        for order in orders:
            order.create()

        found = Order.find_by_customer_id(1)
        self.assertEqual(len(found), 3)
        for order in found:
            self.assertEqual(order.customer_id, 1)
        self.assertEqual(len(Order.find_by_customer_id(2)), 1)
        self.assertEqual(Order.find_by_customer_id(3), [])

    def test_subtotal(self):
        """It should calculate the subtotal from its Items"""
        order = OrderFactory()
        self.assertEqual(order.subtotal, Decimal("0.00"))
        ItemFactory(order=order, quantity=2, unit_price=Decimal("10.50"))
        ItemFactory(order=order, quantity=1, unit_price=Decimal("3.25"))
        self.assertEqual(order.subtotal, Decimal("24.25"))

    def test_serialize_an_order(self):
        """It should Serialize an Order with its Items"""
        order = OrderFactory()
        item = ItemFactory(order=order)
        order.create()
        data = order.serialize()
        self.assertEqual(data["id"], order.id)
        self.assertEqual(data["customer_id"], order.customer_id)
        self.assertEqual(data["status"], order.status.name)
        self.assertEqual(data["subtotal"], float(item.line_total))
        self.assertEqual(data["created_at"], order.created_at.isoformat())
        self.assertEqual(data["updated_at"], order.updated_at.isoformat())
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["id"], item.id)
        self.assertEqual(data["items"][0]["order_id"], order.id)
        self.assertEqual(data["items"][0]["product_id"], item.product_id)

    def test_serialize_a_new_order(self):
        """It should Serialize an Order that has not been saved yet"""
        order = Order(customer_id=5)  # pylint: disable=unexpected-keyword-arg
        data = order.serialize()
        self.assertEqual(data["customer_id"], 5)
        self.assertEqual(data["status"], "NEW")
        self.assertEqual(data["subtotal"], 0.0)
        self.assertIsNone(data["created_at"])
        self.assertIsNone(data["updated_at"])
        self.assertEqual(data["items"], [])

    def test_deserialize_an_order(self):
        """It should Deserialize an Order with its Items"""
        order = OrderFactory()
        ItemFactory(order=order)
        order.create()
        new_order = Order()
        new_order.deserialize(order.serialize())
        self.assertEqual(new_order.customer_id, order.customer_id)
        self.assertEqual(new_order.status, order.status)
        self.assertEqual(len(new_order.items), 1)
        self.assertEqual(new_order.items[0].product_id, order.items[0].product_id)
        self.assertEqual(new_order.items[0].quantity, order.items[0].quantity)
        self.assertEqual(new_order.items[0].unit_price, order.items[0].unit_price)

    def test_deserialize_replaces_items(self):
        """It should replace the Items of an existing Order when items are given"""
        order = OrderFactory()
        ItemFactory(order=order)
        ItemFactory(order=order)
        order.create()

        order = Order.find(order.id)
        data = {"customer_id": order.customer_id, "items": [{"product_id": 9, "quantity": 1, "unit_price": "2.00"}]}
        # deserializing twice must not create duplicate items
        order.deserialize(data)
        order.deserialize(data)
        order.update()

        order = Order.find(order.id)
        self.assertEqual(len(order.items), 1)
        self.assertEqual(order.items[0].product_id, 9)
        self.assertEqual(len(Item.all()), 1)

    def test_deserialize_keeps_items(self):
        """It should keep the Items of an existing Order when items are not given"""
        order = OrderFactory(status=OrderStatus.NEW)
        ItemFactory(order=order)
        order.create()

        order = Order.find(order.id)
        order.deserialize({"customer_id": order.customer_id, "status": "SHIPPED"})
        order.update()

        order = Order.find(order.id)
        self.assertEqual(order.status, OrderStatus.SHIPPED)
        self.assertEqual(len(order.items), 1)

    def test_deserialize_bad_data_leaves_order_unchanged(self):
        """It should not change an Order when the data is invalid"""
        order = OrderFactory(customer_id=1, status=OrderStatus.NEW)
        ItemFactory(order=order)
        order.create()

        order = Order.find(order.id)
        bad_data = {"customer_id": 2, "status": "SHIPPED", "items": [{"product_id": 9, "quantity": 0, "unit_price": "2.00"}]}
        self.assertRaises(DataValidationError, order.deserialize, bad_data)
        self.assertEqual(order.customer_id, 1)
        self.assertEqual(order.status, OrderStatus.NEW)
        self.assertEqual(len(order.items), 1)

    def test_deserialize_default_status(self):
        """It should Deserialize an Order with no status as NEW"""
        order = Order().deserialize({"customer_id": 7})
        self.assertEqual(order.status, OrderStatus.NEW)
        self.assertEqual(order.items, [])

    def test_deserialize_missing_customer_id(self):
        """It should not Deserialize an Order without a customer_id"""
        order = Order()
        self.assertRaises(DataValidationError, order.deserialize, {"status": "NEW"})

    def test_deserialize_bad_customer_id(self):
        """It should not Deserialize an Order with a bad customer_id"""
        order = Order()
        self.assertRaises(DataValidationError, order.deserialize, {"customer_id": "abc"})
        self.assertRaises(DataValidationError, order.deserialize, {"customer_id": True})

    def test_deserialize_non_positive_customer_id(self):
        """It should not Deserialize an Order with a zero or negative customer_id"""
        for customer_id in (-1, 0):
            with self.subTest(customer_id=customer_id):
                order = Order()
                self.assertRaises(DataValidationError, order.deserialize, {"customer_id": customer_id})
                self.assertIsNone(order.customer_id)

    def test_deserialize_smallest_customer_id(self):
        """It should Deserialize an Order with a customer_id of 1"""
        order = Order().deserialize({"customer_id": 1})
        self.assertEqual(order.customer_id, 1)

    def test_deserialize_bad_status(self):
        """It should not Deserialize an Order with an unknown status"""
        order = Order()
        data = {"customer_id": 1, "status": "LOST"}
        self.assertRaises(DataValidationError, order.deserialize, data)

    def test_deserialize_bad_items(self):
        """It should not Deserialize an Order with bad Items"""
        order = Order()
        data = {"customer_id": 1, "items": [{"product_id": 1}]}
        self.assertRaises(DataValidationError, order.deserialize, data)

    def test_deserialize_items_not_a_list(self):
        """It should not Deserialize an Order when items is not a list"""
        order = Order()
        for items in [{}, "", "abc", 5, None]:
            data = {"customer_id": 1, "items": items}
            self.assertRaises(DataValidationError, order.deserialize, data)

    def test_deserialize_with_type_error(self):
        """It should not Deserialize an Order with a TypeError"""
        order = Order()
        self.assertRaises(DataValidationError, order.deserialize, [])
        self.assertRaises(DataValidationError, order.deserialize, None)

    def test_deserialize_with_bad_item_data(self):
        """It should not Deserialize an Order when an item is not a dictionary"""
        order = Order()
        self.assertRaises(DataValidationError, order.deserialize, {"customer_id": 1, "items": [[]]})
