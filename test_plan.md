# COMP3500SEF Test Plan

## 1. Project Purpose

- This system supports logistics operations by integrating user authentication, inventory tracking, order management, exception monitoring, and an operational dashboard.

## 2. My Role

- Bruce — QA Engineer.

## 3. My Duty

- Prepare and execute manual black-box test cases, log defect evidence, verify core system capabilities, and report findings to the development team.

## 4. System Expected Functions and Output

- Authentication and User Management: Provides secure login, logout, credential validation, and role-based access control.
- Inventory Management: Enables viewing, adding, updating, and searching products while enforcing stock limits and validation rules.
- Order Management: Handles order creation, updates, and tracking across statuses including `Pending`, `Departed`, `Customs On Hold`, and `Complete`.
- Exception Monitoring: Detects low stock, delayed shipments, and data anomalies, providing details and follow-up logging.
- Dashboard Summaries: Displays aggregated metrics including active order totals, status breakdowns, low-stock alerts, and open exception counts.

## 5. Expected Flow

- User Authentication: The user logs in with assigned role credentials to access permitted modules.
- Data Management: Staff add or update inventory items and process customer orders.
- Exception Handling: System checks trigger alerts for low stock or delayed orders, which are routed for review.
- Operational Oversight: Managers inspect dashboard metrics and exception logs to ensure smooth end-to-end execution.

## 6. Detailed Functions by Category

### Authentication

- Login validation: Verifies valid/invalid passwords, missing fields, and unknown accounts.
- Session and access control: Handles logout redirection and enforces role-based permissions for Inventory, Customer Service, Operations, and Admin roles.

### Inventory

- Item administration: Supports viewing product lists, adding products, and searching by SKU.
- Stock control: Updates stock levels and validates inputs to prevent negative quantities.

### Orders

- Order processing: Creates, views, and updates customer orders while preventing duplicate order IDs.
- Lifecycle tracking: Manages transitions between `Pending`, `Departed`, `Customs On Hold`, and `Complete`.

### Exceptions

- Monitoring: Flags low-inventory levels, order delay thresholds, and data-quality anomalies.
- Follow-up: Assigns responsibilities, logs resolution notes, and updates alert statuses.

### Dashboard

- Metrics display: Aggregates active order counts, status distributions, and low-stock totals.
- Real-time refresh: Updates summary counters to stay consistent with underlying module records.

## 7. Test Plan (Testing Data & Expected Functions)

### Authentication Testing

- Testing Data: Approved user credentials (e.g., valid accounts, incorrect passwords, missing inputs, unknown usernames).
- Expected Functions: Grants access to valid users, denies access with proper error messages for invalid credentials, enforces session timeout/logout, and restricts unauthorized roles.

### Inventory Testing

- Testing Data: Sample product records, SKUs, quantity values (valid positive numbers, zero, negative quantities), missing required fields.
- Expected Functions: Displays product lists correctly, saves new products, updates stock, rejects negative or incomplete entries, and flags low-stock items.

### Order Management Testing

- Testing Data: Order details, order IDs, status fields (`Pending`, `Departed`, `Customs On Hold`, `Complete`), incomplete forms, duplicate order IDs.
- Expected Functions: Creates and retrieves orders, blocks duplicate IDs, enforces mandatory field validation, and correctly updates order statuses.

### Exception Monitoring Testing

- Testing Data: Test items below threshold, orders past expected dates, invalid record formats, follow-up notes.
- Expected Functions: Triggers low-stock and delayed-order alerts, displays issue details, records follow-up notes, and updates exception statuses.

### Dashboard Summary Testing

- Testing Data: Aggregated totals from inventory, orders, and exception modules.
- Expected Functions: Displays accurate counts for active orders, status breakdowns, low-stock items, and open exceptions, updating immediately upon underlying data changes.

### End-to-End Workflow Testing

- Testing Data: Multi-role scenarios crossing order creation, inventory consumption, and manager oversight.
- Expected Functions: Smooth data flow across modules, accurate event triggers, and strict enforcement of cross-role security boundary permissions.

# Manual User Testing Plan

## 1. Purpose and Scope

This document is a manual, browser-based test plan for the Logistics Management and Exception Monitoring System. It is written for a tester using the system as a real user, with a local app and sample data. Test cases are grouped by the project feature branches:

1. `Dashboard-testing`
2. `Exception-monitoring`
3. `inventory-and-stock`
4. `login-and-user-management`
5. `order-records-and-status`
   Note: The `QAE-testing` branch is excluded. Tests for features that are not available in the current app are included where relevant and marked Not currently testable. This plan is not a unit-test plan and does not require directly calling API endpoints.
   Expected results follow the intended project requirements in the `README` where possible. If the current app visibly behaves differently, record the result as a defect or requirements question rather than treating the mismatch as expected.

## 2. Test Setup and Safety

### Environment

- Use a local development instance and a test database only. Do not run create, update, or delete tests against a production or shared database.
- Start the current app entry point from the repository root with `python run.py`, then open [http://127.0.0.1:5000/](http://127.0.0.1:5000/).
- Keep the terminal open while testing so startup errors and request tracebacks can be recorded.
- Confirm the local `.env` has valid `MONGO_URI` and `MONGO_DB_NAME` entries. Never copy credentials into this document, screenshots, or defect reports.
- Confirm the database is reachable before functional tests. Use a trusted TLS certificate setup; do not work around certificate errors by disabling certificate verification.
- If the dashboard or other screens cannot connect to MongoDB, mark dependent cases Blocked, record the displayed error and terminal traceback, and resolve the environment issue before continuing.

### Test Data

- Keep the sample dataset intact. Create uniquely named test records, for example `UT-<initials>-<date>-<number>`, so they are easy to identify.
- For destructive tests, delete only the record created for that test. Confirm its test identifier before selecting Delete.
- Use separate test records for different boundary conditions. When testing overdue orders, set an expected delivery date safely in the past; avoid relying on the exact current time or date boundary.
- Use placeholder accounts for the four documented roles:
  System Administrator
  Operations Manager
  Inventory / Warehouse Staff
  Customer Service Staff
  *(The tester will decide which accounts are available.)*

### Recording Results

For each test case, record Pass, Fail, or Blocked, the actual result, the date, and any screenshot or defect reference. A case passes only when every checklist step completes and its expected outcome is met.

## 3. Known Implementation Gaps and Behaviors to Watch

These are not changes to the test requirements. They are observations from the current source that should be recorded when the corresponding test runs:

- Login and user-management pages and routes were not present in the current app files inspected. Those cases are not currently testable.
- MongoDB database/collection naming is inconsistent: some current modules use database `Schema` directly while others use `MONGO_DB_NAME`; inventory code uses the `inventory` collection, while the `README` schema names `inventory_items`. Verify the test data is visible in each screen before treating missing records as a functional result.
- Inventory display and dashboard logic mark positive stock at or below the minimum as low stock, while the `README` describes stock *below* the reorder threshold. Exception detection uses a strict below-minimum comparison. Test exactly-at-threshold values and report the inconsistency.
- Delayed-order detection currently requires an order to be more than 24 hours overdue and not complete. The `README` does not define the exact grace period. Treat this as a provisional rule and record it for confirmation.
- The current exception detector creates low-inventory and delayed-order exceptions. Data-quality exception detection, exception assignment, and follow-up actions were not found in the current app workflows; related cases are marked not currently testable.
- Order statuses and transitions currently shown are `Pending`, `Departed`, `Customs On Hold`, and `Complete`. A completed order is terminal in the current workflow.

## 4. Common Startup and Navigation Checks

Do these checks before starting feature cases:

- [ ] Start the app from the repository root and confirm the terminal reports that Flask is running.
- [ ] Open the local URL in a browser and confirm the page responds.
- [ ] Confirm the dashboard can load its data from MongoDB.
- [ ] Check that the sidebar links for Dashboard, Orders, Inventory, and Exceptions open the corresponding pages.
- [ ] If a page fails, save the relevant browser message and terminal traceback, mark dependent tests Blocked, and do not record the failure as an individual feature defect until the shared connection issue is ruled out.

## 5. Dashboard-Testing (`Dashboard-testing`)

### DASH-01 — Open the dashboard

- Possible error: The page returns an error, remains blank/loading, or displays a database/TLS connection error.
- Expected outcome: The dashboard loads and shows the summary cards, exception panels, operations overview, and last-refreshed time.
  Checklist:

- [ ] Open `/` in the browser.
- [ ] Confirm the Dashboard heading and last-refreshed time are visible.
- [ ] Confirm all four summary cards are displayed.
- [ ] Confirm the exception panels and operations overview are present.
- [ ] Record any missing panel, browser error, or terminal traceback.

### DASH-02 — Verify summary counts against known records

- Possible error: One or more summary totals do not change when test data changes, or include the wrong records.
- Expected outcome: Active orders exclude completed orders; open exceptions count Open and In Progress; low-stock totals follow the approved below-threshold rule, with the exact-threshold discrepancy recorded.
  Checklist:

- [ ] Note the existing dashboard totals before creating test data.
- [ ] Create or identify one test order that is not complete and one completed order.
- [ ] Create or identify one active exception and one resolved/closed exception.
- [ ] Create or identify inventory records above, below, and exactly at their minimum stock levels.
- [ ] Refresh the dashboard and compare each displayed total with the records.
- [ ] Record any mismatch and whether the record is exactly at the threshold.

### DASH-03 — Verify operations overview

- Possible error: Status counts, inventory totals, or owner summaries do not match the visible records.
- Expected outcome: Order status counts, total inventory items/stock, low-stock and out-of-stock totals, and active exceptions by owner are displayed consistently with the test dataset.
  Checklist:

- [ ] Record the current test orders by status.
- [ ] Record the test inventory item count and stock quantities.
- [ ] Record active exceptions and their responsible-user values.
- [ ] Refresh the dashboard.
- [ ] Compare the displayed overview values with the records and note any discrepancies.

### DASH-04 — Open an exception panel from the dashboard

- Possible error: A panel link opens an error page, wrong exception type, or empty page despite matching test records.
- Expected outcome: Each panel's "View All Exceptions" link opens the corresponding exception view for delayed orders, low inventory, or data quality.
  Checklist:

- [ ] Click "View All Exceptions" on the Delayed Orders panel.
- [ ] Confirm the exception screen opens and is filtered to delayed orders.
- [ ] Return to the dashboard and repeat for Low Inventory and Data Quality.
- [ ] Record panels that link to the wrong type or to an unavailable workflow.

### DASH-05 — Refresh after a data change

- Possible error: The dashboard continues to show stale counts after refresh.
- Expected outcome: Reloading the dashboard updates its timestamp and reflects database changes.
  Checklist:

- [ ] Note a dashboard total.
- [ ] Make one controlled test-data change in Inventory or Orders.
- [ ] Return to the dashboard and use Refresh or reload the page.
- [ ] Confirm the timestamp changes and the relevant summary changes.
- [ ] Record any count that remains stale.

### DASH-06 — Database unavailable behavior

- Possible error: An unhandled traceback or debug error page is shown instead of a useful error.
- Expected outcome: The user receives a clear indication that the system cannot load data; no misleading success or stale-data state is presented. *(Negative test—perform only if a safe test database can be temporarily made unavailable.)*
  Checklist:

- [ ] Confirm no other tester depends on the local test database.
- [ ] Temporarily make the test database unavailable using the environment's approved method.
- [ ] Reload the dashboard once.
- [ ] Record the browser response and terminal error.
- [ ] Restore database connectivity immediately and verify the dashboard loads again.

## 6. Exception-Monitoring (`Exception-monitoring`)

### EXC-01 — Load the exception desk

- Possible error: Connection status remains at "Loading data" or an error toast appears.
- Expected outcome: The page displays its connection status, summary cards, exception register, and orders list.
  Checklist:

- [ ] Open Exceptions from the sidebar.
- [ ] Confirm the connection status reports a successful database connection.
- [ ] Confirm total orders, active exceptions, and delayed-order counts are displayed.
- [ ] Confirm the exception register and order table load.
- [ ] Record any failed request message or missing section.

### EXC-02 — Filter active versus all exceptions

- Possible error: Resolved/closed exceptions appear in the active view, or disappear from the all view.
- Expected outcome: Active view shows Open and In Progress; All view includes inactive/resolved records as well.
  Checklist:

- [ ] Identify or create one active and one resolved/closed test exception.
- [ ] Select "Active exceptions" and confirm only active records appear.
- [ ] Select "All exceptions" and confirm both records appear.
- [ ] Restore the active filter.

### EXC-03 — Filter by priority

- Possible error: Selecting a priority shows records of another priority or hides matching records.
- Expected outcome: The selected priority filter shows only matching exceptions; "All priorities" removes that restriction.
  Checklist:

- [ ] Identify test exceptions with at least two different priorities.
- [ ] Select each available priority that has a matching record.
- [ ] Confirm all displayed records have the selected priority.
- [ ] Select "All priorities" and confirm matching records return.

### EXC-04 — Detect a low-inventory exception

- Possible error: A below-minimum item does not produce an exception, a duplicate active exception is created, or the priority is incorrect.
- Expected outcome: Running "Detect exceptions" creates an active Low Inventory exception for stock below minimum. Current priority behavior is `Critical` at zero or below, `High` at or below half the minimum, and `Medium` otherwise.
  Checklist:

- [ ] Create or identify a test item with positive stock below its minimum.
- [ ] Open Exceptions and run "Detect exceptions".
- [ ] Confirm a Low Inventory exception appears with the correct item description and related inventory record.
- [ ] Check the priority against the test item's stock/minimum ratio.
- [ ] Run detection again and confirm it does not create an equivalent duplicate active exception.
- [ ] Repeat with a zero-stock test item if safe; confirm it is Critical.

### EXC-05 — Detect an overdue-order exception

- Possible error: An overdue order is missed, a completed order is flagged, or the wrong priority is assigned.
- Expected outcome: A non-complete order more than 24 hours past expected delivery and without an actual delivery date creates an active Delayed Order exception. Current priority is `Medium` through seven days late and `High` after seven days.
  Checklist:

- [ ] Create or identify one non-complete order with an expected delivery date at least two days in the past and no actual delivery date.
- [ ] Run "Detect exceptions".
- [ ] Confirm a Delayed Order exception refers to the test order.
- [ ] Check its description, status, and priority.
- [ ] Confirm an equivalent active exception is not duplicated on a second detection run.
- [ ] Confirm a completed order is not flagged as delayed.

### EXC-06 — Review related-record details

- Possible error: The exception has no understandable description or links to the wrong record.
- Expected outcome: Low-inventory and delayed-order records show a useful description and identify the related inventory item or order.
  Checklist:

- [ ] Locate the test exceptions created in `EXC-04` and `EXC-05`.
- [ ] Compare their descriptions to the associated test records.
- [ ] Confirm the related-record column identifies the correct record type.
- [ ] Record truncated, missing, or incorrect references.

### EXC-07 — Data-quality exception detection

Status: Not currently testable.

- Possible error: No Data Quality exception is created for a deliberately invalid record.
- Expected outcome: Once implemented, the documented data-quality rules should flag invalid records with a clear description and related-record reference.
  Checklist:

- [ ] Confirm whether a data-quality rule and supported invalid-data example have been approved.
- [ ] Check whether the current UI has an action to run data-quality detection.
- [ ] If the rule/action is absent, mark Blocked — feature not implemented, not Pass.
- [ ] Once available, use only a test record, run detection, and verify the resulting exception.

### EXC-08 — Assign or follow up an exception

Status: Not currently testable.

- Possible error: There is no assignment, status-update, or follow-up control.
- Expected outcome: Once implemented, an authorized user can assign the responsible person, record a follow-up, and see the updated status/history.
  Checklist:

- [ ] Look for assignment and follow-up controls on the exception screen.
- [ ] If controls are absent, mark Blocked — feature not implemented.
- [ ] Once available, assign a test exception to a placeholder user and save a follow-up note.
- [ ] Reload the page and confirm the assignment, note, status, and update remain visible.

## 7. Inventory and Stock (`inventory-and-stock`)

### INV-01 — View the inventory list

- Possible error: The list is blank despite known records, fields are missing, or the page errors.
- Expected outcome: Inventory displays SKU, product, current stock, minimum stock, location, and actions.
  Checklist:

- [ ] Open Inventory from the sidebar.
- [ ] Confirm known sample records appear.
- [ ] Confirm each listed record shows its SKU, product, quantities, and location.
- [ ] Record any collection/database mismatch if sample records are not visible.

### INV-02 — Search by SKU

- Possible error: Matching SKU is not found, nonmatching records remain, or search is case-sensitive unexpectedly.
- Expected outcome: Search returns records whose SKU matches the entered text; clearing the query restores the unfiltered list.
  Checklist:

- [ ] Search for a complete test SKU.
- [ ] Confirm the matching item appears and unrelated items do not.
- [ ] Search using lowercase or a distinctive partial SKU.
- [ ] Clear the search and confirm the full list returns.

### INV-03 — Filter low stock and out of stock

- Possible error: Wrong inventory records appear for the selected stock filter.
- Expected outcome: Low Stock Only shows items below the agreed reorder threshold; Out of Stock Only shows zero-stock items. The at-minimum behavior must be recorded because current code differs across screens.
  Checklist:

- [ ] Identify or create an item above minimum, one below minimum, one exactly at minimum, and one at zero stock.
- [ ] Select Low Stock Only and compare the results with the intended below-minimum rule.
- [ ] Record whether the exactly-at-minimum item appears.
- [ ] Select Out of Stock Only and confirm only zero-stock items appear.
- [ ] Reset the filters and confirm all items return.

### INV-04 — Add an inventory item

- Possible error: A valid item is rejected, values are altered, or the saved item does not appear.
- Expected outcome: A new item with a unique SKU and valid product/stock values is saved and shown in the inventory list.
  Checklist:

- [ ] Select Add Item.
- [ ] Enter a unique test SKU, product name, nonnegative current stock, minimum stock, and location.
- [ ] Save the item.
- [ ] Confirm a success message and return to the list.
- [ ] Confirm the new item shows the exact submitted values.

### INV-05 — Reject a duplicate SKU

- Possible error: A duplicate SKU is accepted or an unrelated item is changed.
- Expected outcome: A duplicate SKU is rejected with a clear error and existing inventory remains unchanged.
  Checklist:

- [ ] Note an existing SKU.
- [ ] Attempt to add a new item using that SKU, including a case variation if appropriate.
- [ ] Confirm the app rejects it and identifies the duplicate.
- [ ] Confirm the original item remains unchanged and no second item was added.

### INV-06 — Validate required and numeric fields

- Possible error: Empty required fields or invalid stock values are saved, or a server error appears.
- Expected outcome: Required fields must be supplied and stock fields must accept valid whole-number quantities; invalid input is rejected without saving.
  Checklist:

- [ ] Try to save with SKU or product name blank.
- [ ] Try non-numeric text in each stock field if the browser permits it.
- [ ] Try negative stock and record whether the application rejects it.
- [ ] Confirm invalid submissions do not create or modify records.
- [ ] Record any mismatch between browser validation and server response.

### INV-07 — Update an item

- Possible error: Changes are not saved, unrelated fields change, or update incorrectly creates a duplicate.
- Expected outcome: Editing a test item updates its values and preserves its identity; updating with another item's SKU is rejected.
  Checklist:

- [ ] Open Update for a test-created item.
- [ ] Change product name, stock, minimum, and location.
- [ ] Save and confirm the list shows the changes.
- [ ] Attempt to change its SKU to an existing different item's SKU.
- [ ] Confirm the duplicate is rejected and the item retains its last valid values.

### INV-08 — Cancel item creation/update

- Possible error: Cancel saves partial changes or navigates to an unrelated page.
- Expected outcome: Cancel returns to the inventory list without saving unsaved values.
  Checklist:

- [ ] Open Add Item, enter values, then select Cancel.
- [ ] Confirm no item with the test SKU was created.
- [ ] Open Update for a test item, change a field, then select Cancel.
- [ ] Reopen the item and confirm the unsaved change was not applied.

### INV-09 — Delete a test-created item

- Possible error: Delete occurs without confirmation, the wrong item is deleted, or the item remains after confirmation.
- Expected outcome: Canceling the confirmation leaves the record intact; confirming deletion removes only the selected test-created item.
  Checklist:

- [ ] Create a disposable test item and note its unique SKU.
- [ ] Select Delete and cancel the confirmation; verify the item remains.
- [ ] Select Delete again and confirm only after checking the SKU.
- [ ] Verify the item no longer appears in the list or search.

## 8. Login and User Management (`login-and-user-management`)

Note: These tests reflect the intended roles and access described in the `README`. Because login and user-management routes/screens were not present in the current app files inspected, mark each case Blocked — not currently testable until that branch is integrated.

### AUTH-01 — Sign in with valid credentials

- Possible error: Valid credentials are rejected or the user is not taken into the system.
- Expected outcome: An active user can sign in and sees the system pages permitted for their role.
  Checklist:

- [ ] Select a placeholder account whose role is known.
- [ ] Enter valid credentials and submit.
- [ ] Confirm the user reaches the system and the displayed identity/role is correct.
- [ ] Mark Blocked if no login screen exists.

### AUTH-02 — Reject invalid credentials

- Possible error: Invalid credentials grant access or the error reveals sensitive account details.
- Expected outcome: Invalid username/password combinations are rejected with a safe, understandable message and no authenticated session is created.
  Checklist:

- [ ] Submit a known username with an incorrect password.
- [ ] Submit an unknown username.
- [ ] Confirm both attempts remain unauthenticated and show a safe error.
- [ ] Mark Blocked if no login screen exists.

### AUTH-03 — Sign out

- Possible error: The user remains able to access protected pages after signing out.
- Expected outcome: Signing out ends the session; protected pages require sign-in again.
  Checklist:

- [ ] Sign in with a placeholder account.
- [ ] Select Sign out.
- [ ] Use browser Back and directly revisit a protected page.
- [ ] Confirm protected content is not available without signing in again.
- [ ] Mark Blocked if login/logout is absent.

### AUTH-04 — Verify role-based access

- Possible error: A role can access actions/pages outside its permissions or cannot use its permitted features.
- Expected outcome: Operations Managers can view system areas; Inventory/Warehouse Staff have inventory permissions; Customer Service Staff have order permissions; System Administrators can manage accounts and roles, according to approved access rules.
  Checklist:

- [ ] Sign in as each available placeholder role, one at a time.
- [ ] Confirm permitted navigation and actions are available.
- [ ] Attempt a restricted action by direct navigation if the app provides one.
- [ ] Confirm restricted actions are denied, not merely hidden from navigation.
- [ ] Mark Blocked if authentication or role checks are absent.

### AUTH-05 — Create and update user accounts

- Possible error: A non-admin can manage users, duplicate usernames are accepted, or user changes are not saved.
- Expected outcome: An administrator can create and update accounts with one valid role; non-admin users cannot manage accounts.
  Checklist:

- [ ] Sign in as a placeholder administrator and create a disposable test account.
- [ ] Confirm required fields and role selection are validated.
- [ ] Attempt a duplicate username and confirm it is rejected.
- [ ] Update the test account and confirm the changes persist.
- [ ] Sign in as a non-admin and confirm account-management access is denied.
- [ ] Mark Blocked if account-management screens are absent.

## 9. Order Records and Status (`order-records-and-status`)

### ORD-01 — View and search orders

- Possible error: Known orders do not appear, search results are inaccurate, or order totals/statuses are missing.
- Expected outcome: The page lists orders with customer, status, delivery date, item count, and total; search matches order number or customer.
  Checklist:

- [ ] Open Orders from the sidebar.
- [ ] Confirm sample orders and summary cards load.
- [ ] Search for a complete test order number.
- [ ] Search for a distinctive part of a test customer name.
- [ ] Clear the search and confirm the list returns.

### ORD-02 — Filter orders by status

- Possible error: The selected status filter includes orders of other statuses or omits matching orders.
- Expected outcome: Each status filter shows only orders in that status; "All statuses" restores the full list.
  Checklist:

- [ ] Select each status that has a known test order.
- [ ] Confirm each displayed order has the selected status.
- [ ] Select "All statuses" and confirm all orders return.

### ORD-03 — Create an order with an automatic number

- Possible error: The order is not saved, the generated number is duplicated, or its initial status is wrong.
- Expected outcome: A valid order without a manually entered order number is saved with a unique generated number and `Pending` status.
  Checklist:

- [ ] Select "New order".
- [ ] Enter a unique test customer name and optional valid date, email, and notes.
- [ ] Leave Order number blank and save.
- [ ] Confirm a success message, generated order number, and `Pending` status.
- [ ] Reload the page and confirm the order remains listed.

### ORD-04 — Create an order with items

- Possible error: A valid inventory SKU is rejected, an unknown SKU is accepted when inventory lookup is active, or quantities/totals are wrong.
- Expected outcome: A valid item is attached to the order; quantity and unit price are shown, and subtotal/order total are calculated correctly.
  Checklist:

- [ ] Open a new order and add one item using a known inventory SKU.
- [ ] Enter a positive whole-number quantity and valid unit price if required.
- [ ] Save the order and open its details.
- [ ] Confirm item SKU, product, quantity, unit price, and subtotal.
- [ ] Confirm the order total equals the sum of its item subtotals.
- [ ] Record whether the item lookup can see the inventory test records.

### ORD-05 — Validate order fields

- Possible error: Missing customer name, duplicate order number, malformed email/date, or invalid item data is accepted.
- Expected outcome: Invalid values are rejected with an understandable message and no partial order is created.
  Checklist:

- [ ] Try to save an order with a blank customer name.
- [ ] Try a duplicate order number.
- [ ] Try an invalid email and invalid delivery date.
- [ ] If adding items, try zero/negative/fractional quantity, missing SKU, and negative price.
- [ ] Confirm each invalid submission is rejected and no unintended order appears.

### ORD-06 — View order details

- Possible error: The detail view shows another order's data or omits saved fields/items.
- Expected outcome: Selecting View opens the correct order with its customer, dates, notes, items, and calculated totals.
  Checklist:

- [ ] Select View on a test order.
- [ ] Compare all displayed fields with the values entered.
- [ ] Confirm item subtotals and total are correct.
- [ ] Close the detail view and confirm the order list remains usable.

### ORD-07 — Edit order details

- Possible error: Changes do not persist, the order number/status changes unexpectedly, or invalid edits partially apply.
- Expected outcome: Valid customer/date/email/notes/item updates persist; order number and status are changed only through their dedicated workflow.
  Checklist:

- [ ] Select Edit on a test order.
- [ ] Change customer name or notes and save.
- [ ] Reopen details and confirm the changes persist.
- [ ] Confirm the order number and status remain unchanged.
- [ ] Try one invalid update and confirm no partial update is saved.

### ORD-08 — Change order status through valid transitions

- Possible error: An allowed transition is rejected or the displayed status does not refresh.
- Expected outcome: Allowed transitions match the displayed workflow: `Pending` to `Departed`/`Customs On Hold`; `Departed` to `Customs On Hold`/`Complete`; `Customs On Hold` to `Departed`/`Complete`.
  Checklist:

- [ ] Create or identify a disposable test order in `Pending`.
- [ ] Change it to `Departed` and confirm the confirmation prompt and updated status.
- [ ] Change it through an allowed transition to `Complete`.
- [ ] Confirm the order becomes final and no further status choices are offered.
- [ ] Confirm the order summary counts update after each change.

### ORD-09 — Reject invalid status transitions and verify completion

- Possible error: A disallowed transition succeeds, a completed order can be changed again, or actual delivery is not recorded on completion.
- Expected outcome: Disallowed transitions are unavailable or rejected. Completing an order records its completion/actual-delivery time and makes it terminal.
  Checklist:

- [ ] Identify a test order in `Pending` and check that `Complete` is not an allowed direct transition.
- [ ] Attempt a disallowed transition if the UI permits it.
- [ ] Confirm the order remains in its previous status.
- [ ] Complete a separate test order through allowed transitions.

[ ] Reopen the order and confirm its status and actual-delivery information.
