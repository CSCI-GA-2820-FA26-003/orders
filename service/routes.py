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

"""Orders RESTX resources and Swagger models, following the course lab layout.

The admin page and liveness endpoint retain their Flask routes. The Orders
namespace owns order, item and cancellation resources under the shared /api prefix.
"""

from flask import jsonify, request, url_for, abort
from flask import current_app as app
from flask_restx import Resource, fields
from service.models import Order, Item, OrderStatus, OrderStateError
from service.models.persistent_base import MIN_INTEGER, MAX_INTEGER
from service.common import status
from service.common.api import OrdersApi


@app.route("/")
def index():
    """Serves the Orders admin page"""
    return app.send_static_file("index.html")


@app.route("/health", methods=["GET"])
def health():
    """Return a liveness response without accessing the database."""
    return jsonify(status="OK"), status.HTTP_200_OK


api = OrdersApi(
    app,
    prefix="/api",
    version="1.0.0",
    title="Orders REST API",
    description="Manage orders and their items, including filtering and cancellation.",
    default="orders",
    default_label="Order and item operations",
    doc="/apidocs/",
)


@api.representation("application/json")
def output_json(data, code, headers=None):
    """Preserve jsonify's formatting and Flask JSON provider for every resource."""
    response = app.json.response(data)
    response.status_code = code
    response.headers.extend(headers or {})
    return response


item_input = api.model(
    "ItemInput",
    {
        "product_id": fields.Integer(required=True, description="Product identifier"),
        "quantity": fields.Integer(required=True, min=1, max=999, description="Quantity ordered"),
        "unit_price": fields.Float(required=True, min=0, description="Unit price; numeric strings are also accepted"),
    },
)
item_model = api.inherit(
    "Item",
    item_input,
    {
        "id": fields.Integer(readonly=True, description="Assigned item identifier"),
        "order_id": fields.Integer(readonly=True, description="Parent order identifier"),
        "line_total": fields.Float(readonly=True, description="Quantity multiplied by unit price"),
    },
)
item_update = api.model(
    "ItemUpdate",
    {
        "quantity": fields.Integer(min=1, max=999, description="New quantity"),
        "unit_price": fields.Float(min=0, description="New unit price; numeric strings are also accepted"),
    },
)
order_input = api.model(
    "OrderInput",
    {
        "customer_id": fields.Integer(required=True, min=1, description="Customer identifier"),
        "status": fields.String(enum=[value.name for value in OrderStatus], description="Defaults to NEW on creation"),
        "items": fields.List(fields.Nested(item_input), description="Optional order items"),
    },
)
order_model = api.inherit(
    "Order",
    order_input,
    {
        "id": fields.Integer(readonly=True, description="Assigned order identifier"),
        "items": fields.List(fields.Nested(item_model)),
        "subtotal": fields.Float(readonly=True, description="Sum of item line totals"),
        "created_at": fields.DateTime(readonly=True, description="Creation timestamp"),
        "updated_at": fields.DateTime(readonly=True, description="Last update timestamp"),
    },
)
error_model = api.model(
    "Error",
    {
        "status": fields.Integer(description="HTTP status code"),
        "error": fields.String(description="Error name"),
        "message": fields.String(description="Service error message"),
    },
)

# Models describe the contract without changing the existing model validation
# or serialized responses (for example, numeric string prices and empty lists).


def validate_order_query_parameters():
    """Reject unsupported or repeated order collection query parameters."""
    for parameter in request.args:
        if parameter not in {"customer_id", "status"}:
            abort(status.HTTP_400_BAD_REQUEST, description=f"Unsupported query parameter [{parameter}]")
        if len(request.args.getlist(parameter)) != 1:
            abort(status.HTTP_400_BAD_REQUEST, description=f"Query parameter [{parameter}] must appear once")


@api.route("/orders", endpoint="list_orders")
class OrderCollection(Resource):
    """Create, list and filter orders."""

    @api.doc("list_orders", params={
        "customer_id": {"in": "query", "type": "integer", "description": "Filter by customer"},
        "status": {"in": "query", "description": "Filter by status (case insensitive)"},
    })
    @api.response(200, "Orders returned", [order_model])
    @api.response(400, "Invalid query parameters", error_model)
    def get(self):
        """Returns Orders, optionally filtered by customer_id and status."""
        app.logger.info("Request for order list")
        validate_order_query_parameters()

        customer_id = request.args.get("customer_id")
        if customer_id is not None:
            try:
                customer_id = int(customer_id)
            except ValueError:
                if customer_id.lstrip("+-").isdigit():
                    # Python refuses to convert more than 4300 digits
                    abort(status.HTTP_400_BAD_REQUEST, description="customer_id is out of range")
                abort(
                    status.HTTP_400_BAD_REQUEST,
                    description=f"customer_id must be an integer, not [{customer_id}]",
                )
            if not MIN_INTEGER <= customer_id <= MAX_INTEGER:
                abort(status.HTTP_400_BAD_REQUEST, description="customer_id is out of range")
            app.logger.info("Filtering orders by customer_id: %s", customer_id)

        status_value = request.args.get("status")
        if status_value is not None:
            try:
                order_status = OrderStatus[status_value.upper()]
            except KeyError:
                abort(status.HTTP_400_BAD_REQUEST, description=f"Invalid order status [{status_value}]")
            orders = Order.find_by_status(order_status, customer_id=customer_id)
        elif customer_id is not None:
            orders = Order.find_by_customer_id(customer_id)
        else:
            orders = Order.all()

        results = [order.serialize() for order in orders]
        app.logger.info("Returning %d orders", len(results))
        return results, status.HTTP_200_OK

    @api.doc("create_order")
    @api.expect(order_input, validate=False)
    @api.response(201, "Order created", order_model, headers={"Location": "URL of the created order"})
    @api.response(400, "Invalid order", error_model)
    @api.response(415, "JSON content type required", error_model)
    def post(self):
        """Creates a new Order"""
        app.logger.info("Request to create an Order")

        if not request.is_json:
            abort(
                status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                description="Content-Type must be application/json",
            )

        order = Order()
        order.deserialize(request.get_json())
        order.create()

        location_url = url_for("get_orders", order_id=order.id, _external=True)
        return order.serialize(), status.HTTP_201_CREATED, {"Location": location_url}


@api.route("/orders/<int:order_id>", endpoint="get_orders")
@api.param("order_id", "The order identifier")
class OrderResource(Resource):
    """Read, update or delete a single order."""

    @api.doc("get_order")
    @api.response(200, "Order returned", order_model)
    @api.response(404, "Order not found", error_model)
    def get(self, order_id):
        """Returns a single Order with all of its Items"""
        app.logger.info("Request for Order with id: %s", order_id)

        order = Order.find(order_id)
        if order is None:
            abort(
                status.HTTP_404_NOT_FOUND,
                description=f"Order with id [{order_id}] was not found",
            )

        app.logger.info("Returning Order with id: %s", order_id)
        return order.serialize(), status.HTTP_200_OK

    @api.doc("update_order")
    @api.expect(order_input, validate=False)
    @api.response(200, "Order updated", order_model)
    @api.response(400, "Invalid order", error_model)
    @api.response(404, "Order not found", error_model)
    @api.response(415, "JSON content type required", error_model)
    def put(self, order_id):
        """Updates an existing Order"""
        app.logger.info("Request to update Order with id: %s", order_id)

        if not request.is_json:
            abort(
                status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                description="Content-Type must be application/json",
            )

        order = Order.find(order_id)
        if order is None:
            abort(
                status.HTTP_404_NOT_FOUND,
                description=f"Order with id [{order_id}] was not found",
            )

        order.deserialize(request.get_json())
        order.update()
        app.logger.info("Order with id: %s updated", order_id)
        return order.serialize(), status.HTTP_200_OK

    @api.doc("delete_order")
    @api.response(204, "Order deleted or already absent")
    def delete(self, order_id):
        """Deletes an Order and its Items, returning no content"""
        app.logger.info("Request to delete Order with id: %s", order_id)
        order = Order.find(order_id)
        if order is None:
            # DELETE is idempotent: if the Order is already gone there is nothing to do
            app.logger.info("Order with id: %s not found, nothing to delete", order_id)
            return app.response_class(status=status.HTTP_204_NO_CONTENT)

        order.delete()
        app.logger.info("Order with id: %s deleted", order_id)
        return app.response_class(status=status.HTTP_204_NO_CONTENT)


@api.route("/orders/<int:order_id>/cancel", endpoint="cancel_order")
@api.param("order_id", "The order identifier")
class CancelOrderResource(Resource):
    """Cancel an eligible order without deleting its record."""

    @api.doc("cancel_order")
    @api.response(200, "Order cancelled", order_model)
    @api.response(404, "Order not found", error_model)
    @api.response(409, "Order has shipped or been delivered", error_model)
    def put(self, order_id):
        """Cancels an Order that has not shipped yet."""
        app.logger.info("Request to cancel Order with id: %s", order_id)
        order = Order.find(order_id)
        if order is None:
            abort(
                status.HTTP_404_NOT_FOUND,
                description=f"Order with id [{order_id}] was not found",
            )

        try:
            order.cancel()
        except OrderStateError as error:
            abort(status.HTTP_409_CONFLICT, description=str(error))

        app.logger.info("Order with id: %s cancelled", order_id)
        return order.serialize(), status.HTTP_200_OK


@api.route("/orders/<int:order_id>/items", endpoint="list_order_items")
@api.param("order_id", "The order identifier")
class ItemCollection(Resource):
    """List or add items belonging to an order."""

    @api.doc("list_order_items")
    @api.response(200, "Items returned", [item_model])
    @api.response(404, "Order not found", error_model)
    def get(self, order_id):
        """Returns all Items belonging to the specified Order."""
        app.logger.info("Request for Items in Order with id: %s", order_id)
        order = Order.find(order_id)
        if order is None:
            abort(
                status.HTTP_404_NOT_FOUND,
                description=f"Order with id [{order_id}] was not found",
            )

        results = [item.serialize() for item in order.items]
        app.logger.info("Returning %d Items for Order with id: %s", len(results), order_id)
        return results, status.HTTP_200_OK

    @api.doc("add_order_item")
    @api.expect(item_input, validate=False)
    @api.response(201, "Item created", item_model, headers={"Location": "URL of the created item"})
    @api.response(400, "Invalid item", error_model)
    @api.response(404, "Order not found", error_model)
    @api.response(409, "Order cannot be modified", error_model)
    @api.response(415, "JSON content type required", error_model)
    def post(self, order_id):
        """Adds an Item to an Order and recomputes the Order subtotal"""
        app.logger.info("Request to add an Item to Order with id: %s", order_id)

        if not request.is_json:
            abort(
                status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                description="Content-Type must be application/json",
            )

        order = Order.find(order_id)
        if order is None:
            abort(
                status.HTTP_404_NOT_FOUND,
                description=f"Order with id [{order_id}] was not found",
            )

        if order.status != OrderStatus.NEW:
            abort(
                status.HTTP_409_CONFLICT,
                description=(
                    f"Order with id [{order_id}] has status [{order.status.name}] "
                    "and cannot be modified"
                ),
            )

        data = request.get_json()
        if not isinstance(data, dict):
            abort(
                status.HTTP_400_BAD_REQUEST,
                description="Invalid Item: body of request contained bad or no data",
            )
        for field in ("id", "order_id", "line_total"):
            if field in data:
                abort(
                    status.HTTP_400_BAD_REQUEST,
                    description=f"Invalid Item: '{field}' is read-only and must not be provided",
                )

        item = Item()
        item.deserialize(data)
        if item.product_id <= 0:
            abort(
                status.HTTP_400_BAD_REQUEST,
                description="Invalid Item: product_id must be a positive integer",
            )

        # Single transaction: the append cascades the INSERT, and the Order
        # subtotal (sum of line totals) is recomputed from the new item set
        order.items.append(item)
        order.update()

        location_url = (
            f"{url_for('list_orders', _external=True)}/{order.id}/items/{item.id}"
        )
        app.logger.info("Item with id: %s added to Order with id: %s", item.id, order.id)
        return item.serialize(), status.HTTP_201_CREATED, {"Location": location_url}


@api.route("/orders/<int:order_id>/items/<int:item_id>", endpoint="read_order_item")
@api.param("order_id", "The order identifier")
@api.param("item_id", "The item identifier")
class ItemResource(Resource):
    """Read, partially update or delete an order item."""

    @api.doc("read_order_item")
    @api.response(200, "Item returned", item_model)
    @api.response(404, "Order or item not found", error_model)
    def get(self, order_id, item_id):
        """Returns an Item only when it belongs to the specified Order"""
        app.logger.info("Request to read Item with id: %s from Order with id: %s", item_id, order_id)
        order = Order.find(order_id)
        if order is None:
            abort(
                status.HTTP_404_NOT_FOUND,
                description=f"Order with id [{order_id}] was not found",
            )

        item = Item.find(item_id)
        if item is None or item.order_id != order_id:
            abort(
                status.HTTP_404_NOT_FOUND,
                description=f"Item with id [{item_id}] was not found in Order with id [{order_id}]",
            )

        app.logger.info("Returning Item with id: %s from Order with id: %s", item_id, order_id)
        return item.serialize(), status.HTTP_200_OK

    @api.doc("update_order_item")
    @api.expect(item_update, validate=False)
    @api.response(200, "Item updated", item_model)
    @api.response(400, "Invalid item update", error_model)
    @api.response(404, "Order or item not found", error_model)
    @api.response(415, "JSON content type required", error_model)
    def put(self, order_id, item_id):
        """Updates the quantity and/or unit price of an Item in an Order"""
        app.logger.info("Request to update Item with id: %s in Order with id: %s", item_id, order_id)

        if not request.is_json:
            abort(
                status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                description="Content-Type must be application/json",
            )

        order = Order.find(order_id)
        if order is None:
            abort(
                status.HTTP_404_NOT_FOUND,
                description=f"Order with id [{order_id}] was not found",
            )

        item = Item.find(item_id)
        if item is None or item.order_id != order_id:
            abort(
                status.HTTP_404_NOT_FOUND,
                description=f"Item with id [{item_id}] was not found in Order with id [{order_id}]",
            )

        item.update_fields(request.get_json())
        item.update()
        app.logger.info("Item with id: %s updated in Order with id: %s", item_id, order_id)
        return item.serialize(), status.HTTP_200_OK

    @api.doc("delete_order_item")
    @api.response(204, "Item deleted or already absent")
    def delete(self, order_id, item_id):
        """Deletes an Item belonging to the specified Order, returning no content"""
        app.logger.info("Request to delete Item with id: %s from Order with id: %s", item_id, order_id)
        item = Item.find(item_id)
        if item is None or item.order_id != order_id:
            # DELETE is idempotent: if the Item is not in this Order there is nothing to do
            app.logger.info("Item with id: %s not found in Order with id: %s, nothing to delete", item_id, order_id)
            return app.response_class(status=status.HTTP_204_NO_CONTENT)

        item.delete()
        app.logger.info("Item with id: %s deleted from Order with id: %s", item_id, order_id)
        return app.response_class(status=status.HTTP_204_NO_CONTENT)
