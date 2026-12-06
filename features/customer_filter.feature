Feature: Filter orders by customer ID on the admin page
    As an Orders administrator
    I want to filter orders by customer ID
    So that I can find a customer's orders

Scenario: Find all orders for one customer
    Given two customers have orders with overlapping statuses
    When I filter orders by the first customer
    Then I see only the first customer's orders

Scenario: Combine customer and status filters and clear both
    Given two customers have orders with overlapping statuses
    When I filter orders by the first customer
    And I filter the list to pending orders on the admin page
    Then I see only the first customer's pending order
    When I clear the status filter
    Then both filters are cleared and the full list is restored

Scenario: Find no orders for the selected customer and status
    Given two customers have orders with overlapping statuses
    When I filter orders by the first customer
    And I filter the list to "CANCELLED" orders on the admin page
    Then I see that no orders were found

Scenario Outline: Reject an invalid customer ID
    Given I am on the Orders admin page
    When I filter orders by the customer ID "<customer_id>"
    Then I see a customer ID validation error without stale results

    Examples:
        | customer_id |
        | abc         |
        | 1.5         |
        | 0           |
        | -1          |
        | 2147483648  |
