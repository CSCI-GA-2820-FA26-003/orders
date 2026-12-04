"""
Steps that check the Swagger UI at /apidocs/
"""

from behave import when, then  # pylint: disable=no-name-in-module
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions
from selenium.webdriver.support.ui import WebDriverWait


@when("I open the API documentation")
def step_open_apidocs(context):
    """Load the Swagger UI in the browser"""
    context.driver.get(context.base_url + "/apidocs/")


@then("the Swagger UI loads")
def step_swagger_ui_loads(context):
    """Wait for the Swagger UI to show the API title"""
    found = WebDriverWait(context.driver, context.wait_seconds).until(
        expected_conditions.text_to_be_present_in_element((By.CSS_SELECTOR, ".info .title"), "Orders REST API")
    )
    assert found


@then("it lists the Orders operations under /api/orders")
def step_lists_order_operations(context):
    """Check that the base URL is /api and that the order paths are listed"""
    wait = WebDriverWait(context.driver, context.wait_seconds)
    wait.until(expected_conditions.text_to_be_present_in_element((By.CSS_SELECTOR, ".info"), "/api"))
    # Operations stay hidden until their tag section is expanded
    wait.until(expected_conditions.element_to_be_clickable((By.CSS_SELECTOR, ".opblock-tag"))).click()
    wait.until(expected_conditions.presence_of_element_located((By.CSS_SELECTOR, ".opblock")))
    paths = {
        element.get_attribute("data-path")
        for element in context.driver.find_elements(By.CSS_SELECTOR, ".opblock-summary-path")
    }
    for path in ("/orders", "/orders/{order_id}", "/orders/{order_id}/cancel"):
        assert path in paths, f"{path} is missing from {sorted(paths)}"
