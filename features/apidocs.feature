Feature: Orders API documentation
    As a developer integrating with Orders
    I need browsable API documentation at /apidocs/
    So that I can call the right endpoint with the right parameters

Scenario: Swagger UI loads
    When I open the API documentation
    Then the Swagger UI loads
    And it lists the Orders operations under /api/orders
