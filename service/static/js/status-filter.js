"use strict";

(() => {
  const form = document.getElementById("status_filter_form");
  const customerInput = document.getElementById("filter_customer_id");
  const statusSelect = document.getElementById("filter_status");
  const filterButton = document.getElementById("filter_button");
  const clearButton = document.getElementById("clear_status_filter");
  const results = document.getElementById("order_results");
  const table = document.getElementById("orders_table");
  const rows = document.getElementById("filtered_orders");
  const message = document.getElementById("status_filter_message");
  const controls = [customerInput, statusSelect, filterButton, clearButton];

  /** Fetches orders matching the populated filters. */
  async function loadOrders() {
    const customerId = customerInput.value.trim();
    rows.replaceChildren();
    table.hidden = true;
    customerInput.removeAttribute("aria-invalid");
    if (customerId && (!/^\d+$/.test(customerId) || Number(customerId) < 1 || Number(customerId) > 2147483647)) {
      customerInput.setAttribute("aria-invalid", "true");
      message.className = "alert alert-danger";
      message.textContent = "Enter a Customer ID from 1 to 2147483647.";
      return;
    }

    const parameters = new URLSearchParams();
    if (customerId) {
      parameters.set("customer_id", String(Number(customerId)));
    }
    if (statusSelect.value) {
      parameters.set("status", statusSelect.value);
    }
    const query = parameters.toString();
    const url = query ? `${ORDERS_URL}?${query}` : ORDERS_URL;

    // Lock the controls while loading so an older response cannot replace a newer search.
    controls.forEach((control) => { control.disabled = true; });
    results.setAttribute("aria-busy", "true");
    message.className = "alert alert-info";
    message.textContent = "Loading orders...";

    try {
      const orders = await sendRequest(url);
      if (!Array.isArray(orders)) {
        throw new Error("The Orders service returned an invalid response");
      }
      const fragment = document.createDocumentFragment();
      orders.forEach((order) => {
        const row = document.createElement("tr");
        const values = [
          order.id,
          order.customer_id,
          order.status === "NEW" ? "Pending (NEW)" : order.status,
          Number(order.subtotal).toFixed(2),
        ];
        values.forEach((value, index) => {
          const cell = document.createElement("td");
          cell.textContent = value;
          if (index === 0) {
            cell.className = "order-id";
          }
          row.appendChild(cell);
        });
        fragment.appendChild(row);
      });
      rows.appendChild(fragment);
      table.hidden = orders.length === 0;
      message.className = "alert alert-info";
      message.textContent = orders.length === 0
        ? "No orders found."
        : `${orders.length} order${orders.length === 1 ? "" : "s"} found.`;
    } catch (error) {
      message.className = "alert alert-danger";
      message.textContent = error.message;
    } finally {
      results.setAttribute("aria-busy", "false");
      controls.forEach((control) => { control.disabled = false; });
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    loadOrders();
  });

  clearButton.addEventListener("click", () => {
    customerInput.value = "";
    statusSelect.value = "";
    loadOrders();
  });

  loadOrders();
})();
