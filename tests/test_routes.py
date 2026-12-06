######################################################################
# Copyright 2016, 2024 John J. Rofrano. All Rights Reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
# https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
######################################################################

"""
Orders API Service Test Suite
"""

# pylint: disable=duplicate-code,too-many-lines
import os
import logging
from datetime import datetime
from decimal import Decimal
from unittest import TestCase
from wsgi import app
from service.common import status
from service.models import db, Order, Item, OrderStatus
from tests.factories import OrderFactory, ItemFactory

DATABASE_URI = os.getenv(
    "DATABASE_URI", "postgresql+psycopg://localhost:5432/testdb"
)


######################################################################
#  T E S T   C A S E S
######################################################################
# pylint: disable=too-many-public-methods
class TestOrderService(TestCase):
    """REST API Server Tests"""

    @classmethod
    def setUpClass(cls):
        """Run once before all tests"""
        app.config["TESTING"] = True
        app.config["DEBUG"] = False
        # Set up the test database
        app.config["SQLALCHEMY_DATABASE_URI"] = DATABASE_URI
        app.logger.setLevel(logging.CRITICAL)
        app.app_context().push()

    @classmethod
    def tearDownClass(cls):
        """Run once after all tests"""
        db.session.close()

    def setUp(self):
        """Runs before each test"""
        self.client = app.test_client()
        db.session.query(Item).delete()  # clean up the last tests
        db.session.query(Order).delete()
        db.session.commit()

    def tearDown(self):
        """This runs after each test"""
        db.session.remove()

    ######################################################################
    #  P L A C E   T E S T   C A S E S   H E R E
    ######################################################################

    def test_index(self):
        """It should serve the Orders admin page"""
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("text/html", resp.content_type)
        self.assertIn(b"<h1>Orders</h1>", resp.data)
        resp.close()

    ######################################################################
    #  C R E A T E   A N   O R D E R
    ######################################################################

    def test_create_an_order(self):
        """It should Create an Order"""
        payload = {"customer_id": 123}

        resp = self.client.post("/api/orders", json=payload)

        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.content_type, "application/json")
        data = resp.get_json()
        self.assertIsNotNone(data["id"])
        self.assertEqual(data["customer_id"], 123)
        self.assertEqual(data["status"], "NEW")
        self.assertEqual(data["items"], [])
        self.assertEqual(
            resp.headers["Location"], f"http://localhost/api/orders/{data['id']}"
        )
        self.assertIsNotNone(Order.find(data["id"]))

    def test_create_order_without_customer_id(self):
        """It should not Create an Order without a customer ID"""
        resp = self.client.post("/api/orders", json={})
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Order.all(), [])

    def test_create_order_with_invalid_customer_id(self):
        """It should not Create an Order with an invalid customer ID"""
        resp = self.client.post("/api/orders", json={"customer_id": "invalid"})
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Order.all(), [])

    def test_create_order_with_boolean_customer_id(self):
        """It should not Create an Order with a boolean customer ID"""
        resp = self.client.post("/api/orders", json={"customer_id": True})
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Order.all(), [])

    def test_create_order_with_non_positive_customer_id(self):
        """It should not Create an Order with a zero or negative customer ID"""
        for customer_id in (-1, 0):
            with self.subTest(customer_id=customer_id):
                resp = self.client.post("/api/orders", json={"customer_id": customer_id})
                self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(resp.content_type, "application/json")
                self.assertIn("customer_id", resp.get_json()["message"])
                self.assertEqual(Order.all(), [])

    def test_create_order_with_out_of_range_integer(self):
        """It should reject oversized database integers without exposing SQL."""
        too_large = 99999999999999
        payloads = (
            ({"customer_id": too_large}, "customer_id"),
            ({"customer_id": 1, "items": [
                {"product_id": too_large, "quantity": 1, "unit_price": "1.00"}
            ]}, "product_id"),
        )
        for payload, field in payloads:
            with self.subTest(field=field):
                resp = self.client.post("/api/orders", json=payload)
                self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(resp.get_json(), {
                    "status": status.HTTP_400_BAD_REQUEST,
                    "error": "Bad Request",
                    "message": f"{field} is out of range",
                })
                self.assertEqual(Order.all(), [])

    def test_create_order_with_items(self):
        """It should Create an Order containing Items"""
        payload = {
            "customer_id": 123,
            "items": [
                {"product_id": 456, "quantity": 2, "unit_price": 10.50},
                {"product_id": 789, "quantity": 1, "unit_price": 5.25},
            ],
        }

        resp = self.client.post("/api/orders", json=payload)

        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        data = resp.get_json()
        self.assertEqual(len(data["items"]), 2)
        self.assertEqual(data["subtotal"], 26.25)
        self.assertEqual(data["items"][0]["order_id"], data["id"])
        self.assertEqual(data["items"][1]["order_id"], data["id"])
        self.assertEqual(len(Order.find(data["id"]).items), 2)

    def test_create_order_with_invalid_items(self):
        """It should not Create an Order when Items is not a list"""
        resp = self.client.post(
            "/api/orders", json={"customer_id": 123, "items": "invalid"}
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Order.all(), [])

    def test_create_order_with_malformed_json(self):
        """It should not Create an Order from malformed JSON"""
        resp = self.client.post(
            "/api/orders", data='{"customer_id":', content_type="application/json"
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Order.all(), [])

    def test_create_order_without_json(self):
        """It should not Create an Order without JSON content"""
        resp = self.client.post(
            "/api/orders", data="customer_id=123", content_type="text/plain"
        )
        self.assertEqual(resp.status_code, status.HTTP_415_UNSUPPORTED_MEDIA_TYPE)
        self.assertEqual(Order.all(), [])

    ######################################################################
    #  C A N C E L   A N   O R D E R
    ######################################################################

    def test_cancel_order_without_body(self):
        """It should persist a bodyless cancellation and preserve related data."""
        order = OrderFactory(status=OrderStatus.NEW)
        ItemFactory(order=order)
        ItemFactory(order=order)
        order.create()
        other = OrderFactory(status=OrderStatus.NEW)
        ItemFactory(order=other)
        other.create()
        order_id, other_id = order.id, other.id
        before, other_before = order.serialize(), other.serialize()
        db.session.remove()

        resp = self.client.put(f"/api/orders/{order_id}/cancel")

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.content_type, "application/json")
        self.assertIsNone(resp.request.content_type)
        data = resp.get_json()
        self.assertEqual(data["status"], "CANCELLED")
        for field in ("id", "customer_id", "created_at", "items", "subtotal"):
            self.assertEqual(data[field], before[field])
        db.session.remove()
        self.assertEqual(self.client.get(f"/api/orders/{order_id}").get_json(), data)
        self.assertEqual(self.client.get(f"/api/orders/{other_id}").get_json(), other_before)

    def test_cancel_already_cancelled_order(self):
        """It should keep a cancelled Order and its timestamp unchanged on retries."""
        order = OrderFactory(status=OrderStatus.CANCELLED)
        order.updated_at = datetime(2020, 1, 1)
        ItemFactory(order=order)
        order.create()
        order_id, before = order.id, order.serialize()
        db.session.remove()

        for _ in range(2):
            resp = self.client.put(f"/api/orders/{order_id}/cancel")
            self.assertEqual(resp.status_code, status.HTTP_200_OK)
            self.assertEqual(resp.content_type, "application/json")
            self.assertEqual(resp.get_json(), before)
            db.session.remove()
            self.assertEqual(self.client.get(f"/api/orders/{order_id}").get_json(), before)

    def test_cancel_rejects_fulfilled_orders(self):
        """It should return JSON 409 without modifying shipped or delivered Orders."""
        for order_status in (OrderStatus.SHIPPED, OrderStatus.DELIVERED):
            with self.subTest(status=order_status):
                order = OrderFactory(status=order_status)
                ItemFactory(order=order)
                order.create()
                order_id, before = order.id, order.serialize()
                db.session.remove()

                resp = self.client.put(f"/api/orders/{order_id}/cancel")

                self.assertEqual(resp.status_code, status.HTTP_409_CONFLICT)
                self.assertEqual(resp.content_type, "application/json")
                error = resp.get_json()
                self.assertEqual(set(error), {"status", "error", "message"})
                self.assertEqual(error["status"], status.HTTP_409_CONFLICT)
                self.assertEqual(error["error"], "Conflict")
                self.assertIn(order_status.name, error["message"])
                db.session.remove()
                self.assertEqual(self.client.get(f"/api/orders/{order_id}").get_json(), before)

    def test_cancel_missing_order(self):
        """It should return JSON 404 without creating or modifying any Order."""
        order = OrderFactory(status=OrderStatus.NEW)
        ItemFactory(order=order)
        order.create()
        order_id, before = order.id, order.serialize()
        missing_id = order_id + 1
        db.session.remove()

        resp = self.client.put(f"/api/orders/{missing_id}/cancel")

        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resp.content_type, "application/json")
        error = resp.get_json()
        self.assertEqual(set(error), {"status", "error", "message"})
        self.assertEqual(error["status"], status.HTTP_404_NOT_FOUND)
        self.assertEqual(error["error"], "Not Found")
        self.assertIn(str(missing_id), error["message"])
        db.session.remove()
        self.assertEqual(len(Order.all()), 1)
        self.assertEqual(self.client.get(f"/api/orders/{order_id}").get_json(), before)

    def test_cancel_empty_order(self):
        """It should cancel an empty Order and return a zero subtotal."""
        order = OrderFactory(status=OrderStatus.NEW)
        order.create()
        order_id = order.id
        db.session.remove()

        resp = self.client.put(f"/api/orders/{order_id}/cancel")

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = resp.get_json()
        self.assertEqual(data["status"], "CANCELLED")
        self.assertEqual(data["items"], [])
        self.assertEqual(data["subtotal"], 0)
        db.session.remove()
        self.assertEqual(self.client.get(f"/api/orders/{order_id}").get_json(), data)

    ######################################################################
    #  U P D A T E   A N   O R D E R
    ######################################################################

    def test_update_order(self):
        """It should update an existing Order and return the new representation"""
        order = OrderFactory(customer_id=123)
        ItemFactory(order=order)
        order.create()
        order_id = order.id
        item_id = order.items[0].id
        db.session.remove()

        resp = self.client.put(
            f"/api/orders/{order_id}",
            json={"customer_id": 456, "status": "SHIPPED"},
        )

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.content_type, "application/json")
        data = resp.get_json()
        self.assertEqual(data["id"], order_id)
        self.assertEqual(data["customer_id"], 456)
        self.assertEqual(data["status"], "SHIPPED")
        self.assertEqual([item["id"] for item in data["items"]], [item_id])
        self.assertEqual(Order.find(order_id).customer_id, 456)

    def test_update_order_preserves_omitted_status(self):
        """It should preserve an existing status when status is omitted"""
        order = OrderFactory(customer_id=123, status=OrderStatus.SHIPPED)
        order.create()
        order_id = order.id
        db.session.remove()

        resp = self.client.put(
            f"/api/orders/{order_id}",
            json={"customer_id": 456},
        )

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.get_json()["status"], "SHIPPED")
        db.session.remove()
        found = Order.find(order_id)
        self.assertEqual(found.customer_id, 456)
        self.assertEqual(found.status, OrderStatus.SHIPPED)

    def test_update_order_with_out_of_range_integer(self):
        """It should reject oversized values without changing a stored order."""
        order = OrderFactory(customer_id=123)
        ItemFactory(order=order)
        order.create()
        original = order.serialize()
        too_large = 99999999999999
        payloads = (
            ({"customer_id": too_large}, "customer_id"),
            ({"customer_id": 123, "items": [
                {"product_id": too_large, "quantity": 1, "unit_price": "1.00"}
            ]}, "product_id"),
        )
        for payload, field in payloads:
            with self.subTest(field=field):
                resp = self.client.put(f"/api/orders/{order.id}", json=payload)
                self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(resp.get_json()["message"], f"{field} is out of range")
                db.session.remove()
                self.assertEqual(Order.find(order.id).serialize(), original)

    def test_update_missing_order(self):
        """It should return a JSON 404 when the Order does not exist"""
        resp = self.client.put("/api/orders/0", json={"customer_id": 456})

        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resp.content_type, "application/json")
        data = resp.get_json()
        self.assertEqual(data["status"], status.HTTP_404_NOT_FOUND)
        self.assertEqual(data["error"], "Not Found")
        self.assertIn("Order with id [0] was not found", data["message"])

    def test_update_order_with_invalid_data(self):
        """It should return a JSON 400 for invalid order data"""
        order = OrderFactory()
        order.create()

        resp = self.client.put(
            f"/api/orders/{order.id}", json={"customer_id": "invalid"}
        )

        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(resp.content_type, "application/json")
        self.assertEqual(Order.find(order.id).customer_id, order.customer_id)

    def test_update_order_with_non_positive_customer_id(self):
        """It should not Update an Order with a zero or negative customer ID"""
        order = OrderFactory(customer_id=123)
        order.create()

        for customer_id in (-1, 0):
            with self.subTest(customer_id=customer_id):
                resp = self.client.put(f"/api/orders/{order.id}", json={"customer_id": customer_id})
                self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(resp.content_type, "application/json")
                self.assertIn("customer_id", resp.get_json()["message"])
                self.assertEqual(Order.find(order.id).customer_id, 123)

    def test_update_order_without_json(self):
        """It should return a JSON 415 when the request is not JSON"""
        order = OrderFactory()
        order.create()

        resp = self.client.put(
            f"/api/orders/{order.id}",
            data="customer_id=456",
            content_type="text/plain",
        )

        self.assertEqual(resp.status_code, status.HTTP_415_UNSUPPORTED_MEDIA_TYPE)
        self.assertEqual(resp.content_type, "application/json")

    ######################################################################
    #  L I S T   O R D E R S
    ######################################################################

    def _create_orders(self, count: int) -> list:
        """Factory method to create orders in the database"""
        orders = []
        for _ in range(count):
            order = OrderFactory()
            ItemFactory(order=order)
            order.create()
            orders.append(order)
        return orders

    def test_list_all_orders(self):
        """It should list all Orders"""
        orders = self._create_orders(5)
        resp = self.client.get("/api/orders")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = resp.get_json()
        self.assertIsInstance(data, list)
        self.assertEqual(len(data), 5)
        returned_ids = sorted(order["id"] for order in data)
        self.assertEqual(returned_ids, sorted(order.id for order in orders))

    def test_list_orders_contents(self):
        """It should return each Order as JSON with its Items"""
        order = self._create_orders(1)[0]
        resp = self.client.get("/api/orders")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.content_type, "application/json")
        data = resp.get_json()
        self.assertEqual(len(data), 1)
        returned = data[0]
        self.assertEqual(returned["id"], order.id)
        self.assertEqual(returned["customer_id"], order.customer_id)
        self.assertEqual(returned["status"], order.status.name)
        self.assertEqual(len(returned["items"]), 1)
        self.assertEqual(returned["items"][0]["order_id"], order.id)

    def test_list_orders_empty(self):
        """It should return an empty list when there are no Orders"""
        resp = self.client.get("/api/orders")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.get_json(), [])

    ######################################################################
    #  Q U E R Y   O R D E R S   B Y   C U S T O M E R
    ######################################################################

    def test_query_orders_by_status(self):
        """It should return matching Orders with unchanged serialized Items."""
        expected = {}
        for order_status in OrderStatus:
            order = OrderFactory(status=order_status)
            ItemFactory(order=order)
            order.create()
            expected[order_status] = order.serialize()
        db.session.remove()
        for order_status in OrderStatus:
            for value in (order_status.name, order_status.name.lower(), order_status.name.title()):
                with self.subTest(status=value):
                    resp = self.client.get("/api/orders", query_string={"status": value})
                    self.assertEqual(resp.status_code, status.HTTP_200_OK)
                    self.assertEqual(resp.get_json(), [expected[order_status]])
        self.assertEqual(len(self.client.get("/api/orders").get_json()), len(OrderStatus))

    def test_query_orders_by_status_and_customer(self):
        """It should intersect status and customer filters, including customer zero."""
        expected = None
        for customer_id, order_status in ((0, OrderStatus.NEW), (1, OrderStatus.NEW), (0, OrderStatus.SHIPPED)):
            order = OrderFactory(customer_id=customer_id, status=order_status)
            order.create()
            if customer_id == 0 and order_status == OrderStatus.NEW:
                expected = order.serialize()
        resp = self.client.get("/api/orders?customer_id=0&status=NEW")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.get_json(), [expected])
        resp = self.client.get("/api/orders?customer_id=1&status=SHIPPED")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.get_json(), [])

    def test_query_orders_by_status_no_matches(self):
        """It should return an empty array for a valid status with no matches."""
        for populated in (False, True):
            if populated:
                OrderFactory(status=OrderStatus.NEW).create()
            resp = self.client.get("/api/orders?status=DELIVERED")
            self.assertEqual(resp.status_code, status.HTTP_200_OK)
            self.assertEqual(resp.get_json(), [])

    def test_query_orders_invalid_parameters(self):
        """It should reject invalid, unsupported and repeated filters as JSON 400."""
        order = OrderFactory()
        order.create()
        before = order.serialize()
        for query in (
            "status=pending", "status=", "status=123", "status=%20NEW%20",
            "unknown=NEW", "status=NEW&unknown=x", "status=NEW&status=SHIPPED",
            "customer_id=1&customer_id=2", "status=NEW&customer_id=abc",
        ):
            with self.subTest(query=query):
                resp = self.client.get(f"/api/orders?{query}")
                self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(resp.content_type, "application/json")
                self.assertEqual(resp.get_json()["status"], 400)
                self.assertEqual(resp.get_json()["error"], "Bad Request")
                self.assertTrue(resp.get_json()["message"])
        db.session.remove()
        self.assertEqual(Order.find(before["id"]).serialize(), before)

    def test_query_orders_by_customer(self):
        """It should List only the Orders of the requested customer"""
        for customer_id in [1, 1, 2]:
            order = OrderFactory(customer_id=customer_id)
            ItemFactory(order=order)
            order.create()

        resp = self.client.get("/api/orders", query_string={"customer_id": 1})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = resp.get_json()
        self.assertEqual(len(data), 2)
        for order in data:
            self.assertEqual(order["customer_id"], 1)
            self.assertEqual(len(order["items"]), 1)

    def test_query_orders_by_customer_no_match(self):
        """It should return an empty list when the customer has no Orders"""
        self._create_orders(2)
        resp = self.client.get("/api/orders?customer_id=0")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.get_json(), [])

    def test_query_orders_by_bad_customer_id(self):
        """It should return 400 when customer_id is not an integer"""
        self._create_orders(1)
        for customer_id in ["abc", "1.5", ""]:
            resp = self.client.get("/api/orders", query_string={"customer_id": customer_id})
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertEqual(resp.content_type, "application/json")
            data = resp.get_json()
            self.assertEqual(data["error"], "Bad Request")
            self.assertIn("customer_id", data["message"])

    ######################################################################
    #  R E A D   A N   O R D E R
    ######################################################################

    def test_read_an_order(self):
        """It should Read an Order with all of its Items"""
        order = OrderFactory(customer_id=42)
        ItemFactory(order=order, product_id=100, quantity=2, unit_price=Decimal("10.50"))
        ItemFactory(order=order, product_id=200, quantity=1, unit_price=Decimal("3.25"))
        order.create()
        order_id = order.id
        db.session.remove()

        resp = self.client.get(f"/api/orders/{order_id}")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.content_type, "application/json")
        data = resp.get_json()
        self.assertEqual(data["id"], order_id)
        self.assertEqual(data["customer_id"], 42)
        self.assertEqual(data["subtotal"], 24.25)
        items = sorted(data["items"], key=lambda item: item["product_id"])
        self.assertEqual(len(items), 2)
        self.assertEqual(
            [(item["product_id"], item["quantity"], item["unit_price"]) for item in items],
            [(100, 2, 10.5), (200, 1, 3.25)],
        )
        for item in items:
            self.assertEqual(item["order_id"], order_id)

    def test_read_an_empty_order(self):
        """It should Read an Order that has no Items"""
        order = OrderFactory()
        order.create()

        resp = self.client.get(f"/api/orders/{order.id}")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = resp.get_json()
        self.assertEqual(data["id"], order.id)
        self.assertEqual(data["items"], [])

    def test_out_of_range_ids_in_url(self):
        """It should treat IDs too large for the database as not found"""
        order = self._create_orders(1)[0]
        order_id, item_id = order.id, order.items[0].id
        too_large = 99999999999999
        not_found = (
            ("GET", f"/api/orders/{too_large}", None),
            ("PUT", f"/api/orders/{too_large}", {"customer_id": 1}),
            ("PUT", f"/api/orders/{too_large}/cancel", None),
            ("GET", f"/api/orders/{too_large}/items", None),
            ("POST", f"/api/orders/{too_large}/items", {"product_id": 1, "quantity": 1, "unit_price": "1.00"}),
            ("GET", f"/api/orders/{order_id}/items/{too_large}", None),
            ("PUT", f"/api/orders/{order_id}/items/{too_large}", {"quantity": 2}),
        )
        for method, url, body in not_found:
            with self.subTest(method=method, url=url):
                resp = self.client.open(url, method=method, json=body)
                self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
                self.assertEqual(resp.get_json()["error"], "Not Found")
                self.assertNotIn("SQL", resp.get_json()["message"])

        for url in (f"/api/orders/{too_large}", f"/api/orders/{order_id}/items/{too_large}"):
            with self.subTest(method="DELETE", url=url):
                resp = self.client.delete(url)
                self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        db.session.remove()
        self.assertEqual(Item.find(item_id).order_id, order_id)

    def test_very_long_ids_in_url(self):
        """It should treat IDs longer than Python converts to int as not found"""
        order = self._create_orders(1)[0]
        too_long = "9" * 5000
        for url in (f"/api/orders/{too_long}", f"/api/orders/{order.id}/items/{too_long}"):
            with self.subTest(url=url[:40]):
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
                self.assertIn(too_long, resp.get_json()["message"])
                resp = self.client.delete(url)
                self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)

    def test_list_orders_with_out_of_range_customer_id(self):
        """It should reject a customer_id filter too large for the database"""
        too_long = "9" * 5000
        for query in (
            "customer_id=99999999999999",
            "customer_id=99999999999999&status=NEW",
            f"customer_id={too_long}",
        ):
            with self.subTest(query=query):
                resp = self.client.get(f"/api/orders?{query}")
                self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("customer_id is out of range", resp.get_json()["message"])

    def test_read_order_not_found(self):
        """It should return a JSON 404 when the Order does not exist"""
        resp = self.client.get("/api/orders/0")
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resp.content_type, "application/json")
        data = resp.get_json()
        self.assertEqual(data["status"], status.HTTP_404_NOT_FOUND)
        self.assertEqual(data["error"], "Not Found")
        self.assertIn("Order with id [0] was not found", data["message"])

    def test_create_order_location_can_be_read(self):
        """It should Read the new Order from the Location header after creating it"""
        resp = self.client.post("/api/orders", json={"customer_id": 7})
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        new_order = resp.get_json()

        resp = self.client.get(resp.headers["Location"])
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.get_json(), new_order)

    ######################################################################
    #  D E L E T E   O R D E R S
    ######################################################################

    def test_delete_order_with_items(self):
        """It should delete only the requested Order and all its Items"""
        order = OrderFactory()
        ItemFactory(order=order)
        ItemFactory(order=order)
        order.create()
        other_order = self._create_orders(1)[0]
        order_id = order.id
        item_ids = [item.id for item in order.items]
        other_order_id = other_order.id
        other_item_ids = [item.id for item in other_order.items]
        db.session.remove()

        resp = self.client.delete(f"/api/orders/{order_id}")
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(resp.data, b"")
        db.session.remove()
        self.assertIsNone(Order.find(order_id))
        for item_id in item_ids:
            self.assertIsNone(Item.find(item_id))
        self.assertEqual([order.id for order in Order.all()], [other_order_id])
        self.assertEqual([item.id for item in Item.all()], other_item_ids)
        self.assertEqual(Item.find(other_item_ids[0]).order_id, other_order_id)

    def test_delete_empty_order(self):
        """It should delete an empty Order with a 204 and an empty body"""
        order = OrderFactory()
        order.create()
        order_id = order.id
        db.session.remove()

        resp = self.client.delete(f"/api/orders/{order_id}")
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(resp.data, b"")
        db.session.remove()
        self.assertIsNone(Order.find(order_id))
        self.assertEqual(Item.all(), [])

    def test_delete_missing_order(self):
        """It should return 204 for a missing Order and preserve existing data"""
        order = self._create_orders(1)[0]
        order_id, item_id = order.id, order.items[0].id

        resp = self.client.delete("/api/orders/0")
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(resp.data, b"")
        db.session.remove()
        self.assertIsNotNone(Order.find(order_id))
        self.assertEqual(Item.find(item_id).order_id, order_id)

    def test_delete_order_twice(self):
        """It should return 204 when deleting an Order a second time"""
        order = OrderFactory()
        order.create()
        order_id = order.id

        resp = self.client.delete(f"/api/orders/{order_id}")
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(resp.data, b"")
        resp = self.client.delete(f"/api/orders/{order_id}")
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(resp.data, b"")
        self.assertIsNone(Order.find(order_id))

    ######################################################################
    #  D E L E T E   O R D E R   I T E M S
    ######################################################################

    def _assert_no_content(self, resp):
        """Checks that a DELETE returned 204 No Content with an empty body"""
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(resp.data, b"")

    def test_delete_item_preserves_order_and_other_items(self):
        """It should delete only the requested Item and recalculate its Order's subtotal"""
        order = OrderFactory()
        item = ItemFactory(order=order, quantity=2, unit_price=Decimal("8.25"))
        sibling = ItemFactory(order=order, quantity=3, unit_price=Decimal("4.25"))
        order.create()
        other_order = self._create_orders(1)[0]
        other_data = other_order.serialize()
        order_id, item_id, sibling_id = order.id, item.id, sibling.id
        other_order_id = other_order.id
        self.assertEqual(order.subtotal, Decimal("29.25"))
        db.session.remove()

        resp = self.client.delete(f"/api/orders/{order_id}/items/{item_id}")
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(resp.data, b"")
        db.session.remove()
        self.assertIsNone(Item.find(item_id))
        found = Order.find(order_id)
        self.assertIsNotNone(found)
        self.assertEqual([item.id for item in found.items], [sibling_id])
        self.assertEqual(found.subtotal, Decimal("12.75"))
        self.assertEqual(Order.find(other_order_id).serialize(), other_data)
        self.assertEqual(len(Order.all()), 2)
        self.assertEqual(len(Item.all()), 2)

    def test_delete_last_item_keeps_empty_order(self):
        """It should keep an empty Order with zero subtotal after deleting its last Item"""
        order = self._create_orders(1)[0]
        order_id, item_id = order.id, order.items[0].id
        db.session.remove()

        resp = self.client.delete(f"/api/orders/{order_id}/items/{item_id}")
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(resp.data, b"")
        db.session.remove()
        self.assertIsNone(Item.find(item_id))
        found = Order.find(order_id)
        self.assertIsNotNone(found)
        self.assertEqual(found.items, [])
        self.assertEqual(found.subtotal, Decimal("0.00"))

    def test_delete_item_missing_order(self):
        """It should return 204 when the Order does not exist and preserve the Item"""
        order = self._create_orders(1)[0]
        order_id, item_id = order.id, order.items[0].id
        data = order.serialize()

        resp = self.client.delete(f"/api/orders/0/items/{item_id}")
        self._assert_no_content(resp)
        db.session.remove()
        self.assertEqual(Order.find(order_id).serialize(), data)
        self.assertEqual(Item.find(item_id).order_id, order_id)

    def test_delete_item_missing_item(self):
        """It should return 204 when the Item does not exist and preserve the Order"""
        order = self._create_orders(1)[0]
        order_id = order.id
        missing_item_id = order.items[0].id + 100000
        data = order.serialize()

        resp = self.client.delete(f"/api/orders/{order_id}/items/{missing_item_id}")
        self._assert_no_content(resp)
        db.session.remove()
        self.assertEqual(Order.find(order_id).serialize(), data)

    def test_delete_item_from_wrong_order(self):
        """It should return 204 without deleting an Item that belongs to a different Order"""
        orders = self._create_orders(2)
        order, other_order = orders[0], orders[1]
        order_id, other_order_id = order.id, other_order.id
        item_id = other_order.items[0].id
        data, other_data = order.serialize(), other_order.serialize()

        resp = self.client.delete(f"/api/orders/{order_id}/items/{item_id}")
        self._assert_no_content(resp)
        db.session.remove()
        self.assertEqual(Order.find(order_id).serialize(), data)
        self.assertEqual(Order.find(other_order_id).serialize(), other_data)
        self.assertEqual(Item.find(item_id).order_id, other_order_id)

    def test_delete_item_twice(self):
        """It should return 204 on repeated deletion and keep the Order"""
        order = self._create_orders(1)[0]
        order_id, item_id = order.id, order.items[0].id
        resp = self.client.delete(f"/api/orders/{order_id}/items/{item_id}")
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(resp.data, b"")

        resp = self.client.delete(f"/api/orders/{order_id}/items/{item_id}")
        self._assert_no_content(resp)
        db.session.remove()
        self.assertIsNotNone(Order.find(order_id))
        self.assertEqual(Order.find(order_id).items, [])

    ######################################################################
    #  A D D   O R D E R   I T E M S
    ######################################################################

    def _new_order_with_item(self):
        """Create a modifiable Order with a known subtotal."""
        order = OrderFactory(status=OrderStatus.NEW)
        ItemFactory(order=order, quantity=2, unit_price=Decimal("8.25"))
        order.create()
        return order

    def _assert_add_item_rejected(self, order, expected_status, **kwargs):
        """Check an error response and verify no persisted data changed."""
        order_id = order.id
        before = order.serialize()
        item_count = len(Item.all())
        resp = self.client.post(f"/api/orders/{order_id}/items", **kwargs)
        self.assertEqual(resp.status_code, expected_status)
        self.assertEqual(resp.content_type, "application/json")
        self.assertEqual(resp.get_json()["status"], expected_status)
        error_names = {
            status.HTTP_400_BAD_REQUEST: "Bad Request",
            status.HTTP_409_CONFLICT: "Conflict",
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE: "Unsupported media type",
        }
        self.assertEqual(resp.get_json()["error"], error_names[expected_status])
        self.assertIsInstance(resp.get_json()["message"], str)
        self.assertNotIn("Location", resp.headers)
        db.session.remove()
        self.assertEqual(Order.find(order_id).serialize(), before)
        self.assertEqual(len(Item.all()), item_count)

    def test_add_item_persistence_and_subtotals(self):
        """It should return 201 and persist an Item with the correct Location and totals."""
        for has_existing_item in (False, True):
            with self.subTest(has_existing_item=has_existing_item):
                order = OrderFactory(status=OrderStatus.NEW)
                if has_existing_item:
                    ItemFactory(order=order, quantity=2, unit_price=Decimal("8.25"))
                order.create()
                order_id = order.id
                existing_ids = [item.id for item in order.items]
                db.session.remove()
                payload = {"product_id": 456, "quantity": 3, "unit_price": 4.25}
                resp = self.client.post(f"/api/orders/{order_id}/items", json=payload)
                self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
                self.assertEqual(resp.content_type, "application/json")
                data = resp.get_json()
                self.assertIsInstance(data["id"], int)
                self.assertEqual(data, dict(payload, id=data["id"], order_id=order_id, line_total=12.75))
                self.assertEqual(
                    resp.headers["Location"],
                    f"http://localhost/api/orders/{order_id}/items/{data['id']}",
                )
                db.session.remove()
                self.assertEqual(Item.find(data["id"]).serialize(), data)
                saved = Order.find(order_id)
                self.assertEqual([item.id for item in saved.items], existing_ids + [data["id"]])
                self.assertEqual(saved.status, OrderStatus.NEW)
                self.assertEqual(saved.subtotal, Decimal("29.25" if has_existing_item else "12.75"))
                listed = self.client.get("/api/orders").get_json()
                returned = next(entry for entry in listed if entry["id"] == order_id)
                self.assertEqual(returned, saved.serialize())

    def test_add_item_invalid_fields(self):
        """It should reject missing, read-only, out-of-range, and incorrectly typed fields."""
        order = self._new_order_with_item()
        valid = {"product_id": 456, "quantity": 2, "unit_price": 10.50}
        invalid_payloads = []
        for field in valid:
            invalid_payloads.append({key: value for key, value in valid.items() if key != field})
        for field in ("id", "order_id", "line_total"):
            invalid_payloads.append(dict(valid, **{field: None}))
        for field, values in (
            ("product_id", [0, -1, True, "456", 1.5, None]),
            ("quantity", [0, -1, 1000, True, "2", 1.5, None]),
            ("unit_price", [-1, True, "invalid", "NaN", "Infinity", "100000000.00", "1.001", None]),
        ):
            for value in values:
                invalid_payloads.append(dict(valid, **{field: value}))
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                self._assert_add_item_rejected(order, status.HTTP_400_BAD_REQUEST, json=payload)
                order = Order.find(order.id)

    def test_add_item_invalid_json_body(self):
        """It should reject non-object, empty, and malformed JSON bodies."""
        order = self._new_order_with_item()
        for body in ('null', '[]', '"item"', '123', 'true', '', '{"product_id":'):
            with self.subTest(body=body):
                self._assert_add_item_rejected(
                    order, status.HTTP_400_BAD_REQUEST, data=body, content_type="application/json"
                )
                order = Order.find(order.id)

    def test_add_item_missing_order(self):
        """It should return a JSON 404 and preserve existing Orders and Items."""
        order = self._new_order_with_item()
        before = order.serialize()
        order_id = order.id
        resp = self.client.post(
            f"/api/orders/{order_id + 100000}/items",
            json={"product_id": 456, "quantity": 2, "unit_price": 10.50},
        )
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resp.content_type, "application/json")
        self.assertEqual(resp.get_json()["status"], status.HTTP_404_NOT_FOUND)
        self.assertNotIn("Location", resp.headers)
        db.session.remove()
        self.assertEqual(Order.find(order_id).serialize(), before)
        self.assertEqual(len(Item.all()), 1)

    def test_add_item_all_non_new_statuses(self):
        """It should return JSON 409 for every non-NEW Order status without changing data."""
        for order_status in (OrderStatus.SHIPPED, OrderStatus.DELIVERED, OrderStatus.CANCELLED):
            with self.subTest(order_status=order_status):
                order = self._new_order_with_item()
                order.status = order_status
                order.update()
                self._assert_add_item_rejected(
                    order, status.HTTP_409_CONFLICT,
                    json={"product_id": 456, "quantity": 2, "unit_price": 10.50},
                )

    def test_add_item_unsupported_content_types(self):
        """It should return JSON 415 for missing or unsupported Content-Type."""
        order = self._new_order_with_item()
        for content_type in (None, "text/plain", "application/x-www-form-urlencoded"):
            with self.subTest(content_type=content_type):
                self._assert_add_item_rejected(
                    order, status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    data='{"product_id":456,"quantity":2,"unit_price":10.50}',
                    content_type=content_type,
                )
                order = Order.find(order.id)

    ######################################################################
    #  R E A D   A N   O R D E R   I T E M
    ######################################################################

    def _assert_read_item_not_found(self, resp, message):
        """Checks the common JSON response for an Item lookup that cannot be resolved"""
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resp.content_type, "application/json")
        data = resp.get_json()
        self.assertEqual(data["status"], status.HTTP_404_NOT_FOUND)
        self.assertEqual(data["error"], "Not Found")
        self.assertIn(message, data["message"])

    def test_read_order_item(self):
        """It should return the requested Item's fields without changing any data"""
        order = OrderFactory()
        item = ItemFactory(order=order, product_id=123, quantity=3, unit_price=Decimal("2.35"))
        ItemFactory(order=order)
        order.create()
        other_order = self._create_orders(1)[0]
        order_id, item_id, other_order_id = order.id, item.id, other_order.id
        before, other_before = order.serialize(), other_order.serialize()
        db.session.remove()

        resp = self.client.get(f"/api/orders/{order_id}/items/{item_id}")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.content_type, "application/json")
        self.assertEqual(
            resp.get_json(),
            {"id": item_id, "order_id": order_id, "product_id": 123,
             "quantity": 3, "unit_price": 2.35, "line_total": 7.05},
        )
        db.session.remove()
        self.assertEqual(Order.find(order_id).serialize(), before)
        self.assertEqual(Order.find(other_order_id).serialize(), other_before)
        self.assertEqual(len(Order.all()), 2)
        self.assertEqual(len(Item.all()), 3)

    def test_read_item_missing_order(self):
        """It should return JSON 404 when the parent Order does not exist"""
        order = self._create_orders(1)[0]
        order_id, item_id = order.id, order.items[0].id
        before = order.serialize()

        resp = self.client.get(f"/api/orders/0/items/{item_id}")
        self._assert_read_item_not_found(resp, "Order with id [0] was not found")
        db.session.remove()
        self.assertEqual(Order.find(order_id).serialize(), before)

    def test_read_item_missing_item(self):
        """It should return JSON 404 when the Item does not exist"""
        order = self._create_orders(1)[0]
        order_id = order.id
        before = order.serialize()

        resp = self.client.get(f"/api/orders/{order_id}/items/0")
        self._assert_read_item_not_found(
            resp, f"Item with id [0] was not found in Order with id [{order_id}]"
        )
        db.session.remove()
        self.assertEqual(Order.find(order_id).serialize(), before)

    def test_read_item_from_empty_order(self):
        """It should return JSON 404 for an empty Order without changing it"""
        order = OrderFactory()
        order.create()
        order_id = order.id
        before = order.serialize()

        resp = self.client.get(f"/api/orders/{order_id}/items/0")
        self._assert_read_item_not_found(
            resp, f"Item with id [0] was not found in Order with id [{order_id}]"
        )
        db.session.remove()
        self.assertEqual(Order.find(order_id).serialize(), before)

    def test_read_item_from_wrong_order(self):
        """It should not expose an Item through a different Order's URL"""
        orders = self._create_orders(2)
        order, other_order = orders[0], orders[1]
        order_id, other_order_id, item_id = order.id, other_order.id, other_order.items[0].id
        before, other_before = order.serialize(), other_order.serialize()

        resp = self.client.get(f"/api/orders/{order_id}/items/{item_id}")
        self._assert_read_item_not_found(
            resp, f"Item with id [{item_id}] was not found in Order with id [{order_id}]"
        )
        db.session.remove()
        self.assertEqual(Order.find(order_id).serialize(), before)
        self.assertEqual(Order.find(other_order_id).serialize(), other_before)

    ######################################################################
    #  L I S T   O R D E R   I T E M S
    ######################################################################

    def test_list_order_items(self):
        """It should list all Items belonging to an Order without changing any data."""
        order = OrderFactory()
        for product_id, quantity, price in ((101, 2, "3.25"), (102, 3, "4.50"), (103, 1, "0.00")):
            ItemFactory(order=order, product_id=product_id, quantity=quantity, unit_price=Decimal(price))
        order.create()
        other_order = self._create_orders(1)[0]
        order_id, other_order_id = order.id, other_order.id
        before, other_before = order.serialize(), other_order.serialize()
        db.session.remove()

        resp = self.client.get(f"/api/orders/{order_id}/items")

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.content_type, "application/json")
        data = resp.get_json()
        self.assertIsInstance(data, list)
        self.assertEqual(len(data), 3)
        self.assertEqual(data, before["items"])
        self.assertTrue(all(item["order_id"] == order_id for item in data))
        db.session.remove()
        self.assertEqual(Order.find(order_id).serialize(), before)
        self.assertEqual(Order.find(other_order_id).serialize(), other_before)
        self.assertEqual(len(Item.all()), 4)

    def test_list_empty_order_items(self):
        """It should return a JSON empty array for an existing Order with no Items."""
        order = OrderFactory()
        order.create()
        order_id = order.id
        before = order.serialize()
        self._create_orders(1)
        db.session.remove()

        resp = self.client.get(f"/api/orders/{order_id}/items")

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.content_type, "application/json")
        self.assertEqual(resp.get_json(), [])
        db.session.remove()
        self.assertEqual(Order.find(order_id).serialize(), before)
        self.assertEqual(len(Item.all()), 1)

    def test_list_items_missing_order(self):
        """It should return a JSON 404 for a missing Order and preserve existing data."""
        order = self._create_orders(1)[0]
        order_id = order.id
        before = order.serialize()
        missing_id = order_id + 100000
        db.session.remove()

        resp = self.client.get(f"/api/orders/{missing_id}/items")

        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resp.content_type, "application/json")
        data = resp.get_json()
        self.assertEqual(data["status"], status.HTTP_404_NOT_FOUND)
        self.assertEqual(data["error"], "Not Found")
        self.assertIn(f"Order with id [{missing_id}] was not found", data["message"])
        db.session.remove()
        self.assertEqual(Order.find(order_id).serialize(), before)
        self.assertEqual(len(Order.all()), 1)
        self.assertEqual(len(Item.all()), 1)

    ######################################################################
    #  U P D A T E   A N   O R D E R   I T E M
    ######################################################################

    def _assert_update_item_not_found(self, resp, message):
        """Checks the common JSON response for a missing order or item"""
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(resp.content_type, "application/json")
        data = resp.get_json()
        self.assertEqual(data["status"], status.HTTP_404_NOT_FOUND)
        self.assertEqual(data["error"], "Not Found")
        self.assertIn(message, data["message"])

    def test_update_order_item_recalculates_totals(self):
        """It should update an Item and recalculate its line and order totals"""
        order = OrderFactory()
        item = ItemFactory(order=order, product_id=123, quantity=2, unit_price=Decimal("8.25"))
        sibling = ItemFactory(order=order, quantity=1, unit_price=Decimal("4.25"))
        order.create()
        order_id, item_id, sibling_id = order.id, item.id, sibling.id
        db.session.remove()

        resp = self.client.put(f"/api/orders/{order_id}/items/{item_id}", json={"quantity": 5})

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.content_type, "application/json")
        self.assertEqual(
            resp.get_json(),
            {"id": item_id, "order_id": order_id, "product_id": 123,
             "quantity": 5, "unit_price": 8.25, "line_total": 41.25},
        )
        db.session.remove()
        found = Order.find(order_id)
        self.assertEqual(found.subtotal, Decimal("45.50"))
        self.assertEqual(found.items[1].id, sibling_id)

    def test_update_order_item_price_and_quantity(self):
        """It should update both mutable Item fields in one request"""
        order = OrderFactory()
        item = ItemFactory(order=order, quantity=2, unit_price=Decimal("8.25"))
        order.create()

        resp = self.client.put(
            f"/api/orders/{order.id}/items/{item.id}",
            json={"quantity": 3, "unit_price": "2.50"},
        )

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.get_json()["line_total"], 7.5)
        db.session.remove()
        found = Item.find(item.id)
        self.assertEqual(found.quantity, 3)
        self.assertEqual(found.unit_price, Decimal("2.50"))

    def test_update_order_item_price_only(self):
        """It should change only the price and recalculate totals"""
        order = OrderFactory()
        item = ItemFactory(order=order, quantity=2, unit_price=Decimal("8.25"))
        order.create()
        order_id, item_id = order.id, item.id
        db.session.remove()

        resp = self.client.put(
            f"/api/orders/{order_id}/items/{item_id}", json={"unit_price": "3.50"}
        )

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = resp.get_json()
        self.assertEqual(data["quantity"], 2)
        self.assertEqual(data["unit_price"], 3.5)
        self.assertEqual(data["line_total"], 7.0)
        db.session.remove()
        found = Item.find(item_id)
        self.assertEqual(found.quantity, 2)
        self.assertEqual(found.unit_price, Decimal("3.50"))
        self.assertEqual(Order.find(order_id).subtotal, Decimal("7.00"))

    def test_update_missing_order_item(self):
        """It should return 404 when the parent Order does not exist"""
        resp = self.client.put("/api/orders/0/items/1", json={"quantity": 2})
        self._assert_update_item_not_found(resp, "Order with id [0] was not found")

    def test_update_missing_item(self):
        """It should return 404 when the Item does not exist"""
        order = OrderFactory()
        order.create()

        resp = self.client.put(f"/api/orders/{order.id}/items/0", json={"quantity": 2})
        self._assert_update_item_not_found(
            resp, f"Item with id [0] was not found in Order with id [{order.id}]"
        )

    def test_update_item_from_wrong_order(self):
        """It should not update an Item through another Order's URL"""
        orders = self._create_orders(2)
        order, other_order = orders[0], orders[1]
        item = other_order.items[0]
        before = item.quantity

        resp = self.client.put(f"/api/orders/{order.id}/items/{item.id}", json={"quantity": 9})
        self._assert_update_item_not_found(
            resp, f"Item with id [{item.id}] was not found in Order with id [{order.id}]"
        )
        db.session.remove()
        self.assertEqual(Item.find(item.id).quantity, before)

    def test_update_item_with_invalid_data_preserves_item(self):
        """It should reject invalid mutable values without changing the Item"""
        order = OrderFactory()
        item = ItemFactory(order=order, quantity=2, unit_price=Decimal("8.25"))
        order.create()

        resp = self.client.put(f"/api/orders/{order.id}/items/{item.id}", json={"quantity": 0})
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        db.session.remove()
        found = Item.find(item.id)
        self.assertEqual(found.quantity, 2)
        self.assertEqual(found.unit_price, Decimal("8.25"))

    def test_update_item_rejects_invalid_body_and_values(self):
        """It should reject invalid requests without changing the saved Item"""
        order = OrderFactory()
        item = ItemFactory(order=order, quantity=2, unit_price=Decimal("8.25"))
        order.create()
        order_id, item_id = order.id, item.id
        before = item.serialize()
        db.session.remove()

        invalid_bodies = [
            {},
            [],
            "quantity=3",
            {"discount": 5},
            {"quantity": True},
            {"quantity": 1000},
            {"unit_price": True},
            {"unit_price": -1},
            {"unit_price": "NaN"},
            {"unit_price": "Infinity"},
            {"unit_price": "-Infinity"},
            {"unit_price": "100000000"},
            {"unit_price": "1.234"},
            {"quantity": 3, "unit_price": -1},
        ]
        for body in invalid_bodies:
            with self.subTest(body=body):
                resp = self.client.put(
                    f"/api/orders/{order_id}/items/{item_id}", json=body
                )
                self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(Item.find(item_id).serialize(), before)
                db.session.remove()
                self.assertEqual(Item.find(item_id).serialize(), before)

    def test_update_item_rejects_immutable_fields(self):
        """It should not allow an Item identity or ownership field to be changed"""
        order = OrderFactory()
        item = ItemFactory(order=order, quantity=2)
        order.create()
        before = item.serialize()

        resp = self.client.put(f"/api/orders/{order.id}/items/{item.id}", json={"order_id": 999})
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        db.session.remove()
        self.assertEqual(Item.find(item.id).serialize(), before)

    def test_update_item_without_json(self):
        """It should return 415 when the request is not JSON"""
        order = OrderFactory()
        item = ItemFactory(order=order)
        order.create()

        resp = self.client.put(
            f"/api/orders/{order.id}/items/{item.id}",
            data="quantity=2",
            content_type="text/plain",
        )
        self.assertEqual(resp.status_code, status.HTTP_415_UNSUPPORTED_MEDIA_TYPE)

    def test_update_item_with_malformed_json(self):
        """It should return 400 for malformed JSON"""
        order = OrderFactory()
        item = ItemFactory(order=order)
        order.create()

        resp = self.client.put(
            f"/api/orders/{order.id}/items/{item.id}",
            data='{"quantity":',
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
