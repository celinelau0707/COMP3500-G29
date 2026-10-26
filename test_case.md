# Login_and_user_managment

| ID | Possible error | Test case to verify | Expected result |
|---|---|---|---|
| L_01 | Login page fields or button are missing. | Open the login page and inspect the username field, password field, and login button. | All required login controls are visible. |
| L_02 | Valid active users cannot log in. | Submit valid credentials for an active account. | Login succeeds and redirects to the home page. |
| L_03 | An incorrect password is accepted or gives an unclear response. | Submit a valid username with an incorrect password. | Login is rejected with a generic invalid-credentials message. |
| L_04 | An unknown username is accepted or gives a different response from an incorrect password. | Submit a username that does not exist. | Login is rejected with the same generic invalid-credentials message. |
| L_05 | A disabled account can log in. | Submit valid credentials for a disabled account. | Login is rejected. |
| L_06 | Whitespace in a username prevents a valid login. | Submit valid credentials with leading or trailing spaces in the username. | The username is trimmed and the matching account can log in. |
| L_07 | Username matching is unexpectedly case-sensitive. | Submit valid credentials using a different letter casing for the username. | Username lookup is case-insensitive and login succeeds. |
| L_08 | An authenticated user cannot access a protected page. | Log in, then visit a page requiring authentication. | The signed-in user can access the page. |
| L_09 | An unauthenticated visitor can access a protected page. | Visit the home page without logging in. | The request redirects to the login page. |
| L_10 | Logging out does not clear the session. | Log in, log out, then try to visit a protected page. | The session is cleared, a confirmation message appears, and protected pages require login again. |
| L_11 | A logged-out visitor can access user management. | While logged out, open the user-management page. | The request redirects to the login page. |
| L_12 | A non-administrator can access user-management pages. | Log in as a non-administrator and open user-management pages. | Each request is denied with HTTP 403. |
| L_13 | The administrator's user list omits account information or actions. | Log in as an administrator and open the user list. | Account names, emails, roles, statuses, and management actions are shown. |
| L_14 | The new-account form is missing required fields or roles. | As an administrator, open the new-account form. | All required fields and available roles are shown. |
| L_15 | A valid new account is not saved or cannot log in. | Create an account with valid details and a password of at least 8 characters, then log in with it. | The account appears in the user list and can log in with the new password. |
| L_16 | An account is created with required fields missing. | Submit the new-account form with one or more required fields missing. | Creation is rejected and no account is added. |
| L_17 | A password shorter than 8 characters is accepted during account creation. | Attempt to create an account with a password shorter than 8 characters. | Creation is rejected with the minimum-length message. |
| L_18 | A duplicate username is accepted. | Attempt to create an account using an existing username, including with different letter casing. | The duplicate username is rejected. |
| L_19 | A new account's password is stored in plaintext. | Create an account and inspect its password value in the data store. | The password is stored as a hash, not as plaintext. |
| L_20 | User profile or role changes are not saved correctly. | Edit a user's full name, email, and role, then review the user list. | The changes appear in the list and the selected role is applied. |
| L_21 | A deactivated account remains active. | Deactivate an account through the edit form, then try to log in with it. | The account shows Disabled and can no longer log in. |
| L_22 | A reactivated account remains disabled. | Reactivate a disabled account, then try to log in with valid credentials. | The account shows Active and can log in. |
| L_23 | Requests for a nonexistent user do not return a not-found response. | Open the edit and password-reset pages using a nonexistent user ID. | Each request returns HTTP 404. |
| L_24 | A short password is accepted during password reset. | Submit a password reset with a password shorter than 8 characters. | The reset is rejected and the existing password still works. |
| L_25 | A password reset succeeds when confirmation does not match. | Submit a new password and a different confirmation value. | The reset is rejected and the existing password still works. |
| L_26 | A valid password reset does not update the user's credentials. | Submit a valid password reset with matching values, then try both the new and previous passwords. | The new password works and the previous password no longer works. |
| L_27 | The password generator does not populate or display the generated password. | On the password-reset form, select Generate one for me. | A password is populated in both password fields and shown in the temporary generated-password box. |
| L_28 | An invalid role ID is saved to a user account. | Submit an invalid role ID in a crafted account-creation or edit request. | The request is rejected and no invalid role is saved. |

# Dashboard

| ID | Possible error | Test case to verify | Expected result |
|---|---|---|---|
| d_01 | Completed orders are incorrectly counted as active. | Create orders in Pending, Departed, Customs On Hold, and Complete statuses. Compare the active-order count with the project's definition of “active.” | The count includes only statuses defined as active and excludes Complete orders. |
| d_02 | Orders are missing from, or counted more than once in, the status breakdown. | Create several orders across all supported statuses and compare each dashboard status count with the underlying order records. | Each order appears exactly once under its correct status, and the status counts add up to the total number of orders. |
| d_03 | Low-stock items are counted incorrectly at the minimum-stock boundary. | Create inventory items with stock below, equal to, and above their minimum stock level. | Low-stock counts follow the project's defined threshold rule consistently, including at the boundary. |
| d_04 | Zero-stock items are omitted from low-stock results. | Create an active inventory item with zero stock and a positive minimum-stock level. | The item is included in the low-stock summary. |
| d_05 | Resolved exceptions are counted as open. | Create exceptions in open and resolved/closed statuses, then compare the dashboard count with the records. | Only exceptions considered open by the project's status rules are counted. |
| d_06 | Exceptions are grouped under the wrong type or omitted from the type breakdown. | Create open exceptions for each supported exception type and compare the dashboard breakdown with the records. | Each exception is counted once under its correct type, and the type counts reconcile with the open-exception total. |
| d_07 | Inventory totals are calculated from the wrong field or include duplicate items. | Create inventory records with different stock quantities; compare the dashboard totals with the underlying records. | Displayed item, unit, or value totals match the defined metric and the source data. |
| d_08 | Dashboard summaries become inaccurate when records have missing or invalid data. | Add a record with a missing optional field or an invalid status/type, then load the dashboard. | The page remains usable and does not silently show misleading totals; invalid data is handled according to the project's validation rules. |
| d_09 | Empty data causes blank metrics, errors, or broken charts. | Load the dashboard when there are no orders, inventory items, or exceptions. | Metrics show appropriate zero or empty states, and charts render without errors. |
| d_10 | Dashboard values remain stale after records change. | Change an order status, inventory quantity, or exception status, then reload or refresh the dashboard. | The relevant summaries reflect the latest saved data. |
| d_11 | A chart disagrees with its displayed summary count. | Compare each dashboard chart's values and labels with the corresponding count cards and source records. | Chart data and displayed totals agree. |
| d_12 | A user can see dashboard information outside their permitted role access. | Sign in as each supported role and try to access the dashboard and its data. | Dashboard access and visible information follow the project's role permissions. |
| d_13 | A data-source failure is displayed as valid zero counts. | Make the dashboard's data source unavailable, then load the page. | The failure is reported clearly; the dashboard does not present failed queries as genuine zero values. |
