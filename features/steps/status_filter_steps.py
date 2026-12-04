"""Selenium steps for order filtering, including browser-only fixtures."""

from secrets import randbelow

from behave import given, when, then  # pylint: disable=no-name-in-module
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions
from selenium.webdriver.support.ui import Select, WebDriverWait


def wait_for_search(context):
    """Wait until the current request finishes and the controls are usable."""
    WebDriverWait(context.driver, context.wait_seconds).until(
        lambda driver: driver.find_element(By.ID, "filter_button").is_enabled()
    )


def remove_fixture(context, order_id):
    """Remove only this scenario's order using the admin page."""
    context.driver.get(context.base_url)
    lookup = context.driver.find_element(By.ID, "lookup_order_id")
    lookup.send_keys(str(order_id))
    context.driver.find_element(By.ID, "lookup_button").click()
    WebDriverWait(context.driver, context.wait_seconds).until(
        lambda driver: driver.find_element(By.ID, "order_detail_id").text == str(order_id)
    )
    context.driver.find_element(By.ID, "delete_button").click()
    WebDriverWait(context.driver, context.wait_seconds).until(expected_conditions.alert_is_present()).accept()
    WebDriverWait(context.driver, context.wait_seconds).until(
        lambda driver: f"Order {order_id} deleted" in driver.find_element(By.ID, "flash_message").text
    )


def create_fixture(context, order_status, customer_id=8501):
    """Create and, if needed, update an order through the admin page."""
    context.driver.get(context.base_url)
    context.driver.find_element(By.ID, "create_customer_id").send_keys(str(customer_id))
    context.driver.find_element(By.ID, "create_button").click()
    WebDriverWait(context.driver, context.wait_seconds).until(
        lambda driver: driver.find_element(By.ID, "created_order_id").text.isdigit()
    )
    order_id = int(context.driver.find_element(By.ID, "created_order_id").text)
    context.add_cleanup(remove_fixture, context, order_id)
    if order_status != "NEW":
        lookup = context.driver.find_element(By.ID, "lookup_order_id")
        lookup.send_keys(str(order_id))
        context.driver.find_element(By.ID, "lookup_button").click()
        WebDriverWait(context.driver, context.wait_seconds).until(
            lambda driver: driver.find_element(By.ID, "order_detail_id").text == str(order_id)
        )
        Select(context.driver.find_element(By.ID, "update_status")).select_by_value(order_status)
        context.driver.find_element(By.ID, "update_button").click()
        WebDriverWait(context.driver, context.wait_seconds).until(
            lambda driver: driver.find_element(By.ID, "order_detail_status").text == order_status
        )
    return order_id


@given("there is a pending order and an order with a different status")
@given('there is a pending order and a "{order_status}" order')
def step_prepare_status_orders(context, order_status="SHIPPED"):
    """Open the page with two orders whose statuses differ."""
    context.pending_order_id = create_fixture(context, "NEW")
    context.other_order_id = create_fixture(context, order_status)
    context.driver.get(context.base_url)
    wait_for_search(context)


@when("I filter the list to pending orders on the admin page")
def step_filter_pending(context):
    """Pending orders use the existing NEW API status."""
    step_filter_status(context, "NEW")


@when('I filter the list to "{order_status}" orders on the admin page')
def step_filter_status(context, order_status):
    """Select a status and submit the real search form."""
    wait_for_search(context)
    Select(context.driver.find_element(By.ID, "filter_status")).select_by_value(order_status)
    context.driver.find_element(By.ID, "filter_button").click()
    wait_for_search(context)


@when("I filter the list to all orders on the admin page")
def step_filter_all(context):
    """An empty selection must omit the status query parameter."""
    step_filter_status(context, "")


@when("I clear the status filter")
def step_clear_status(context):
    """Use the clear action to restore all orders."""
    wait_for_search(context)
    context.driver.find_element(By.ID, "clear_status_filter").click()
    wait_for_search(context)


def result_ids(context):
    """Read IDs from their own cells so partial numeric matches cannot pass."""
    wait_for_search(context)
    if not context.driver.find_element(By.ID, "orders_table").is_displayed():
        return set()
    return {
        int(cell.text)
        for cell in context.driver.find_elements(By.CSS_SELECTOR, "#order_results td.order-id")
    }


@then("I see the pending order ID in the results")
def step_pending_present(context):
    """The matching NEW order is visible."""
    assert context.pending_order_id in result_ids(context)


@then("the other order ID is absent from the results")
def step_other_absent(context):
    """A different status must be excluded."""
    assert context.other_order_id not in result_ids(context)


@then("I see the other order ID in the results")
def step_other_present(context):
    """The chosen non-NEW status is visible."""
    assert context.other_order_id in result_ids(context)


@then("the pending order ID is absent from the results")
def step_pending_absent(context):
    """The unselected NEW status must be excluded."""
    assert context.pending_order_id not in result_ids(context)


@then("I see both order IDs in the results")
def step_both_present(context):
    """The full list includes both fixture orders again."""
    assert {context.pending_order_id, context.other_order_id} <= result_ids(context)


@then("all statuses are selected")
def step_all_selected(context):
    """Clearing also resets the displayed selection."""
    selected = Select(context.driver.find_element(By.ID, "filter_status")).first_selected_option
    assert selected.get_attribute("value") == ""


def stub_next_search(context, body, response_status):
    """Simulate one list response in the browser, then restore real requests."""
    wait_for_search(context)
    context.driver.execute_script(
        """
        const originalFetch = window.fetch;
        const body = arguments[0];
        const status = arguments[1];
        window.fetch = (url, options) => {
            if (String(url).startsWith(ORDERS_URL) && (!options || options.method === "GET")) {
                window.fetch = originalFetch;
                return Promise.resolve(new Response(JSON.stringify(body), {
                    status, headers: {"Content-Type": "application/json"}
                }));
            }
            return originalFetch(url, options);
        };
        """,
        body,
        response_status,
    )


@given("the next order search returns no matches")
def step_no_matching_orders(context):
    """Exercise an empty result without deleting any existing data."""
    stub_next_search(context, [], 200)


@then("I see that no orders were found")
def step_empty_results(context):
    """The empty response is explained and leaves no stale rows."""
    assert "No orders found" in context.driver.find_element(By.ID, "status_filter_message").text
    assert not result_ids(context)


@given("the next order search fails")
def step_failed_search(context):
    """Simulate the service's normal JSON error envelope."""
    stub_next_search(context, {"status": 503, "error": "Service Unavailable", "message": "Search unavailable"}, 503)


@then("I see an order search error without stale results")
def step_search_error(context):
    """The failure is visible and the old list cannot be mistaken for a result."""
    assert "Search unavailable" in context.driver.find_element(By.ID, "status_filter_message").text
    assert not result_ids(context)


@given("two customers have orders with overlapping statuses")
def step_prepare_customer_orders(context):
    """Create three orders through the admin page."""
    context.customer_id = 1_000_000_000 + 2 * randbelow(500_000_000)
    context.customer_pending_id = create_fixture(context, "NEW", context.customer_id)
    context.customer_shipped_id = create_fixture(context, "SHIPPED", context.customer_id)
    other_customer_pending_id = create_fixture(context, "NEW", context.customer_id + 1)
    context.driver.get(context.base_url)
    context.unfiltered_ids = result_ids(context)
    assert {context.customer_pending_id, context.customer_shipped_id, other_customer_pending_id} <= context.unfiltered_ids


@when("I filter orders by the first customer")
def step_filter_customer(context):
    """Submit the first customer's ID using the search form."""
    step_submit_customer(context, str(context.customer_id))


@when('I filter orders by the customer ID "{customer_id}"')
def step_submit_customer(context, customer_id):
    """Enter the customer filter and wait for the rendered results."""
    wait_for_search(context)
    field = context.driver.find_element(By.ID, "filter_customer_id")
    field.clear()
    field.send_keys(customer_id)
    context.driver.find_element(By.ID, "filter_button").click()
    wait_for_search(context)


@then("I see only the first customer's orders")
def step_customer_results(context):
    assert result_ids(context) == {context.customer_pending_id, context.customer_shipped_id}


@then("I see only the first customer's pending order")
def step_combined_results(context):
    assert result_ids(context) == {context.customer_pending_id}


@then("I see a customer ID validation error without stale results")
def step_invalid_customer(context):
    message = context.driver.find_element(By.ID, "status_filter_message")
    assert "Enter a Customer ID" in message.text
    assert context.driver.find_element(By.ID, "filter_customer_id").get_attribute("aria-invalid") == "true"
    assert not result_ids(context)


@then("both filters are cleared and the full list is restored")
def step_customer_clear(context):
    assert context.driver.find_element(By.ID, "filter_customer_id").get_attribute("value") == ""
    step_all_selected(context)
    assert result_ids(context) == context.unfiltered_ids
