# Order (default testing date is 27/10/2026)

**Case:** Before Delivery date (On Time)

**expected result:** no reminder needed

| Order Number     | Customer name | Customer email                    | Expected Delivery Date | Notes |
| :--------------- | ------------- | --------------------------------- | ---------------------- | ----- |
| (auto generate)  | QA-Alexander  | `alexander.classic@example.com` | 10/11/2026             |       |
| (auto generate)  | QA-Elena      | `elena.timeless@example.com`    | 2/11/2026              |       |
| (auto generate)  | QA-Liam       | `liam.modern@example.com`       | 4/11/2026              |       |
| (auto generate)  | QA-Maya       | `maya.sweet@example.com`        | 12/11/2026             |       |
| (auto generate)  | QA-Julian     | `julian.elegant@example.com`    | 14/11/2026             |       |

**Case:** At Delivery date (On TIme)

**expected result:** no reminder needed

| Order Number     | Customer name | Customer email                    | Expected Delivery Date | Notes |
| ---------------- | ------------- | --------------------------------- | ---------------------- | ----- |
| (auto generate)  | QA-Alexander  | `alexander.classic@example.com` | 27/10/2026             |       |
|  (auto generate) | QA-Elena      | `elena.timeless@example.com`    | 27/10/2026             |       |
|  (auto generate) | QA-Liam       | `liam.modern@example.com`       | 27/10/2026             |       |
|  (auto generate) | QA-Maya       | `maya.sweet@example.com`        | 27/10/2026             |       |
|  (auto generate) | QA-Julian     | `julian.elegant@example.com`    | 27/10/2026             |       |


**Case:** After Delivery date (Delay)

**expected result:** "Past due" notice

| Order Number     | Customer name | Customer email                    | Expected Delivery Date | Notes |
| ---------------- | ------------- | --------------------------------- | ---------------------- | ----- |
| (auto generate)  | QA-Alexander  | `alexander.classic@example.com` | 10/10/2026             |       |
|  (auto generate) | QA-Elena      | `elena.timeless@example.com`    | 13/10/2026             |       |
|  (auto generate) | QA-Liam       | `liam.modern@example.com`       | 15/10/2026             |       |
|  (auto generate) | QA-Maya       | `maya.sweet@example.com`        | 22/10/2026             |       |
|  (auto generate) | QA-Julian     | `julian.elegant@example.com`    | 26/10/2026             |       |


# Inventory

**Case:** Current Stock > Minimum Stock Level

**expected result:** remain normal

| SKU    | Product Name  | Current Stock | Minimum Stock Level | Location |
| ------ | ------------- | ------------- | ------------------- | -------- |
| SKU200 | QA-hirecare   | 200           | 20                  | Kolkata  |
| SKU201 | QA-toy        | 50            | 5                   | Kolkata  |
| SKU202 | QA-medicine   | 500           | 100                 | Kolkata  |
| SKU203 | QA-dictionary | 1000          | 200                 | Kolkata  |
| SKU204 | QA-skincare   | 30            | 10                  | Kolkata  |


**Case:** Current Stock = Minimum Stock Level

**expected result:** remain normal

| SKU    | Product Name  | Current Stock | Minimum Stock Level | Location |
| ------ | ------------- | ------------- | ------------------- | -------- |
| SKU205 | QA-hirecare   | 20            | 20                  | Kolkata  |
| SKU206 | QA-toy        | 5             | 5                   | Kolkata  |
| SKU207 | QA-medicine   | 100           | 100                 | Kolkata  |
| SKU208 | QA-dictionary | 200           | 200                 | Kolkata  |
| SKU209 | QA-skincare   | 10            | 10                  | Kolkata  |


**Case:** Current Stock < Minimum Stock Level

**expected result:** red highlight required

| SKU    | Product Name  | Current Stock | Minimum Stock Level | Location |
| ------ | ------------- | ------------- | ------------------- | -------- |
| SKU210 | QA-hirecare   | 5             | 20                  | Kolkata  |
| SKU211 | QA-toy        | 3             | 5                   | Kolkata  |
| SKU212 | QA-medicine   | 32            | 100                 | Kolkata  |
| SKU213 | QA-dictionary | 133           | 200                 | Kolkata  |
| SKU214 | QA-skincare   | 4             | 10                  | Kolkata  |


**Case:** Current Stock = 0

**expected result:** red highlight + notice required

| SKU    | Product Name  | Current Stock | Minimum Stock Level | Location |
| ------ | ------------- | ------------- | ------------------- | -------- |
| SKU215 | QA-hirecare   | 0             | 20                  | Kolkata  |
| SKU216 | QA-toy        | 0             | 5                   | Kolkata  |
| SKU217 | QA-medicine   | 0             | 100                 | Kolkata  |
| SKU218 | QA-dictionary | 0             | 200                 | Kolkata  |
| SKU219 | QA-skincare   | 0             | 10                  | Kolkata  |
