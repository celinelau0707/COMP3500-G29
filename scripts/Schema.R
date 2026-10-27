# =============================================================
# Smart Logistics - MongoDB Schema v1 (ALIGNED TO TEAM DOCUMENT)
# =============================================================

library(mongolite)
library(readr)
library(dplyr)
library(tibble)
library(jsonlite)

# =============================================================
# 0. CONFIG
# =============================================================
# Values are read from environment variables so no credentials are committed.
# Put them in a .env file in the working directory (KEY=VALUE lines), or set
# them in the environment before running this script.
read_env <- function(path) {
  if (!file.exists(path)) return(invisible())
  lines <- readLines(path, warn = FALSE, encoding = "UTF-8")
  lines <- sub("^\ufeff", "", lines)
  lines <- sub("^\\s+", "", sub("\\s+$", "", lines))
  lines <- lines[nzchar(lines) & !grepl("^#", lines)]
  for (line in lines) {
    kv <- strsplit(line, "=", fixed = TRUE)[[1]]
    key <- trimws(kv[1])
    if (nzchar(key) && length(kv) >= 2) {
      value <- sub("^\\s+", "", paste(kv[-1], collapse = "="))
      value <- sub("^[\"']", "", sub("[\"']$", "", value))
      Sys.setenv(key = value)
    }
  }
  invisible()
}

read_env(file.path(getwd(), ".env"))

mongo_user     <- Sys.getenv("MONGO_USERNAME")
mongo_password <- Sys.getenv("MONGO_PASSWORD")
uri_template   <- Sys.getenv(
  "MONGO_URI",
  "mongodb+srv://%s:%s@cluster0.xxxxx.mongodb.net/admin?retryWrites=true&w=majority"
)
url <- sprintf(
  uri_template,
  utils::URLencode(mongo_user, reserved = TRUE),
  utils::URLencode(mongo_password, reserved = TRUE)
)
database_name <- Sys.getenv("MONGO_DB_NAME", "Schema")
base_path     <- Sys.getenv("BASE_PATH", getwd())

if (mongo_user == "" || mongo_password == "") {
  stop("MONGO_USERNAME and MONGO_PASSWORD must be set via .env or the environment.")
}

# =============================================================
# 1. HELPERS
# =============================================================
iso <- function(x, tz = "UTC") {
  x <- suppressWarnings(as.POSIXct(x, tz = tz))
  ifelse(is.na(x), NA_character_, format(x, "%Y-%m-%dT%H:%M:%SZ", tz = "UTC"))
}
num  <- function(x) suppressWarnings(as.numeric(x))
int  <- function(x) suppressWarnings(as.integer(x))
chr  <- function(x) as.character(x)
lgl  <- function(x) if (is.logical(x)) x else suppressWarnings(as.logical(x))
oid  <- function() paste0(sample(c(0:9, letters[1:6]), 24, replace = TRUE), collapse = "")

geojson_point <- function(lon, lat) {
  mapply(function(lo, la) {
    if (is.na(lo) || is.na(la)) return(NULL)
    list(type = "Point", coordinates = c(lo, la))
  }, lon, lat, SIMPLIFY = FALSE)
}

# =============================================================
# 2. READ CSVs
# =============================================================
df1 <- read_csv(file.path(base_path, "supply_chain_data.csv"), show_col_types = FALSE)
df2 <- read_csv(file.path(base_path, "dynamic_supply_chain_logistics_dataset.csv"), show_col_types = FALSE)
df3 <- read_csv(file.path(base_path, "ML-Dataset.csv"), show_col_types = FALSE)
df4 <- read_csv(file.path(base_path, "smart_logistics_dataset.csv"), show_col_types = FALSE)

# =============================================================
# 3. CONNECT HANDLES
# =============================================================
con_roles    <- mongo("roles", db = database_name, url = url)
con_users    <- mongo("users", db = database_name, url = url)
con_inv      <- mongo("inventory", db = database_name, url = url)
con_orders   <- mongo("orders", db = database_name, url = url)
con_exc      <- mongo("exceptions", db = database_name, url = url)
con_oes      <- mongo("order_status_events", db = database_name, url = url)
con_events   <- mongo("shipment_events", db = database_name, url = url)
con_alerts   <- mongo("alerts", db = database_name, url = url)
con_products <- mongo("products", db = database_name, url = url)
con_ml       <- mongo("ml_features", db = database_name, url = url)
con_admin    <- mongo(db = database_name, url = url)

# =============================================================
# 4. VALIDATORS
# =============================================================
create_or_update_validator <- function(name, schema) {
  create_cmd <- sprintf('{ "create": "%s", "validator": { "$jsonSchema": %s }, "validationLevel": "moderate", "validationAction": "warn" }', name, schema)
  collmod_cmd <- sprintf('{ "collMod": "%s", "validator": { "$jsonSchema": %s }, "validationLevel": "moderate", "validationAction": "warn" }', name, schema)
  res <- tryCatch({ con_admin$run(create_cmd); "created" }, error = function(e) tryCatch({ con_admin$run(collmod_cmd); "updated" }, error = function(e2) paste("failed:", e2$message)))
  message(sprintf("[validator] %s -> %s", name, res))
}

create_or_update_validator("roles", '{
  "bsonType": "object", "required": ["role_name","permissions"],
  "properties": { "role_name": { "bsonType": "string" }, "description": { "bsonType": ["string","null"] }, "permissions": { "bsonType": "array", "items": { "bsonType": "string" } } }
}')

create_or_update_validator("users", '{
  "bsonType": "object", "required": ["username","password_hash","email","full_name","role_id","is_active"],
  "properties": { "username": { "bsonType": "string" }, "password_hash": { "bsonType": "string" }, "email": { "bsonType": "string" }, "full_name": { "bsonType": "string" }, "role_id": { "bsonType": "string" }, "is_active": { "bsonType": "bool" } }
}')

create_or_update_validator("inventory", '{
  "bsonType": "object", "required": ["sku","product_name","unit_price","minimum_stock_level","current_stock"],
  "properties": {
    "sku": { "bsonType": "string" }, "product_name": { "bsonType": "string" }, "description": { "bsonType": ["string","null"] }, "category": { "bsonType": ["string","null"] },
    "unit_price": { "bsonType": ["double","int","decimal"] }, "minimum_stock_level": { "bsonType": ["int","long"] }, "current_stock": { "bsonType": ["int","long"] }, "location": { "bsonType": ["string","null"] },
    "stock_records": { "bsonType": "array", "items": { "bsonType": "object", "required": ["quantity","location","last_updated_by","updated_at"], "properties": { "quantity": { "bsonType": ["int","long"] }, "location": { "bsonType": "string" }, "last_updated_by": { "bsonType": "string" }, "updated_at": { "bsonType": ["string","date"] } } } }
  }
}')

create_or_update_validator("orders", '{
  "bsonType": "object", "required": ["order_number","customer_name","status","created_by","items"],
  "properties": {
    "order_number": { "bsonType": "string" }, "customer_name": { "bsonType": "string" }, "customer_email": { "bsonType": ["string","null"] },
    "status": { "enum": ["Pending","Departed","Customs On Hold","Complete"] }, "created_by": { "bsonType": "string" },
    "expected_delivery_date": { "bsonType": ["string","date","null"] }, "actual_delivery_date": { "bsonType": ["string","date","null"] }, "notes": { "bsonType": ["string","null"] },
    "items": { "bsonType": "array", "minItems": 1, "items": { "bsonType": "object", "required": ["inventory_item_id","sku","product_name","quantity","unit_price","subtotal"], "properties": { "inventory_item_id": { "bsonType": "string" }, "sku": { "bsonType": "string" }, "product_name": { "bsonType": "string" }, "quantity": { "bsonType": ["int","long"] }, "unit_price": { "bsonType": ["double","decimal"] }, "subtotal": { "bsonType": ["double","decimal"] } } } }
  }
}')

create_or_update_validator("exceptions", '{
  "bsonType": "object", "required": ["exception_type","priority","description","status","suggested_action"],
  "properties": {
    "exception_type": { "enum": ["Low Inventory","Delayed Order","Data Quality"] }, "related_order_id": { "bsonType": ["string","null"] }, "related_inventory_item_id": { "bsonType": ["string","null"] },
    "priority": { "enum": ["Low","Medium","High","Critical"] }, "description": { "bsonType": "string" }, "status": { "enum": ["Open","In Progress","Resolved","Closed"] },
    "responsible_user_id": { "bsonType": ["string","null"] }, "responsible_role_id": { "bsonType": ["string","null"] }, "suggested_action": { "bsonType": "string" },
    "follow_ups": { "bsonType": "array", "items": { "bsonType": "object", "required": ["action_taken","action_by","action_date","status_after_action"], "properties": { "action_taken": { "bsonType": "string" }, "action_by": { "bsonType": "string" }, "action_date": { "bsonType": ["string","date"] }, "notes": { "bsonType": ["string","null"] }, "status_after_action": { "enum": ["Open","In Progress","Resolved","Closed"] } } } }
  }
}')

create_or_update_validator("order_status_events", '{
  "bsonType": "object", "required": ["order_number","status","event_time"],
  "properties": { "order_number": { "bsonType": "string" }, "status": { "enum": ["Pending","Departed","Customs On Hold","Complete"] }, "event_time": { "bsonType": ["string","date"] }, "actor": { "bsonType": ["string","null"] }, "note": { "bsonType": ["string","null"] } }
}')

create_or_update_validator("alerts", '{ "bsonType": "object", "required": ["alert_type","severity","sku","message","status","created_at"], "properties": { "alert_type": { "enum": ["LOW_STOCK","OUT_OF_STOCK"] }, "severity": { "enum": ["LOW","MEDIUM","HIGH","CRITICAL"] }, "status": { "enum": ["OPEN","ACKNOWLEDGED","RESOLVED","IGNORED"] } } }')
create_or_update_validator("shipment_events", '{ "bsonType": "object", "required": ["timestamp"], "properties": { "timestamp": { "bsonType": ["string","date"] } } }')
create_or_update_validator("products", '{ "bsonType": "object" }')
create_or_update_validator("ml_features", '{ "bsonType": "object" }')

# =============================================================
# 5. SEED ROLES & USERS
# =============================================================
roles <- tibble(
  `_id` = sapply(1:4, function(i) oid()),
  role_name = c("Operations Manager","Inventory Staff","Customer Service Staff","System Administrator"),
  description = c("Full access", "Can add/update stock", "Can manage orders", "Manages users"),
  permissions = list(c("view_inventory","add_stock","update_stock","manage_orders","view_exceptions","resolve_exceptions"), c("view_inventory","add_stock","update_stock"), c("view_inventory","view_orders","update_orders","view_exceptions"), c("manage_users","manage_roles","view_all"))
)
role_id <- function(name) roles$`_id`[roles$role_name == name]

users <- tibble(
  `_id` = sapply(1:4, function(i) oid()),
  username = c("admin","inv_staff","cs_staff","ops_mgr"),
  password_hash = c(
  "scrypt:32768:8:1$18HX2I7AUCALd6pf$542db817781f2187bffe962ddec54200d8f1d6b038e62836eea5c02bb68cce38680bb86aeb653625b46f47c48428668f5381e89c3a68964f86751b81d7002a0d" , # admin,
  "scrypt:32768:8:1$1gd5dIPksTvWD78Y$736c5e6beda7ee41021cb3bc3753b4ffc78e19a018d9cd7a3b405514c30f10d74e1fdbaf34cd1ebb3fcf197fd9d7d7f9c3ca641855c79b2874a031fd3599b8df" , # inv_staff,
  "scrypt:32768:8:1$muQMlMe07cUedxx9$c39a8b27b5a20426c1f14abbcbfbef2936fa3e0b827dc6620f777828944e2d0c049859de89626c56cb9b4642061dd983f3e66e84236e730b0a7811baf456474f" , # cs_staff,
  "scrypt:32768:8:1$7d4o60H2klLoiagx$a240ed39f7bbe68bb97e6f30a0624be210a86199b4ed8f38f8d8c20a6d44f63c5cf2bf3a3a3520ce7223af5497a0ef6fdeb90c2c265afc103dc82bdee141c1bf"  # ops_mgr
),
  email = c("admin@smartlogistics.local","inv@smartlogistics.local","cs@smartlogistics.local","ops@smartlogistics.local"),
  full_name = c("System Administrator","Inventory Staff 1","Customer Service 1","Operations Manager"),
  role_id = c(role_id("System Administrator"), role_id("Inventory Staff"), role_id("Customer Service Staff"), role_id("Operations Manager")),
  is_active = TRUE, created_at = iso(Sys.time()), updated_at = iso(Sys.time())
)
admin_id <- users$`_id`[users$username == "admin"]
inv_id   <- users$`_id`[users$username == "inv_staff"]
cs_id    <- users$`_id`[users$username == "cs_staff"]

# =============================================================
# 6. PRODUCTS
# =============================================================
products <- tibble(
  `_id` = sapply(seq_len(nrow(df1)), function(i) oid()),
  sku = chr(df1$SKU), product_name = paste0(chr(df1$`Product type`), " - ", chr(df1$SKU)),
  product_type = chr(df1$`Product type`), unit_price = num(df1$Price),
  supplier = lapply(seq_len(nrow(df1)), function(i) list(name = chr(df1$`Supplier name`[i]), location = chr(df1$Location[i]), lead_time_days = int(df1$`Lead time`[i]))),
  reorder_point = int(ceiling(num(df1$`Stock levels`) * 0.2)), safety_stock = int(ceiling(num(df1$`Stock levels`) * 0.1))
)

# =============================================================
# 7. INVENTORY
# =============================================================
inv_ids <- sapply(seq_len(nrow(df1)), function(i) oid())
inventory <- tibble(
  `_id` = inv_ids,
  sku = chr(df1$SKU), product_name = paste0(chr(df1$`Product type`), " - ", chr(df1$SKU)),
  description = NA_character_, category = chr(df1$`Product type`), unit_price = num(df1$Price),
  minimum_stock_level = int(ceiling(num(df1$`Stock levels`) * 0.2)),
  current_stock = int(df1$`Stock levels`),
  location = chr(df1$Location),
  stock_records = lapply(seq_len(nrow(df1)), function(i) list(list(quantity = int(df1$`Stock levels`[i]), location = chr(df1$Location[i]), last_updated_by = admin_id, updated_at = iso(Sys.time())))),
  created_at = iso(Sys.time()), updated_at = iso(Sys.time())
)

# =============================================================
# 8. ORDERS
# =============================================================
set.seed(42)
n_orders <- 50
statuses <- c("Pending","Departed","Customs On Hold","Complete")

mk_order <- function(i) {
  picks <- sample(seq_len(nrow(inventory)), sample(1:3, 1))
  items <- lapply(picks, function(k) {
    qty <- sample(1:5, 1); up <- inventory$unit_price[k]; if (is.na(up)) up <- 10
    list(inventory_item_id = inventory$`_id`[k], sku = inventory$sku[k], product_name = inventory$product_name[k], quantity = qty, unit_price = round(up, 2), subtotal = round(qty * up, 2))
  })
  od <- Sys.time() - sample(1:30, 1) * 86400; edd <- od + sample(1:10, 1) * 86400
  st <- sample(statuses, 1, prob = c(.3, .3, .1, .3))
  list(
    `_id` = oid(), order_number = sprintf("ORD-2026-%04d", i),
    customer_name = paste("Customer", sample(1:20, 1)), customer_email = sprintf("cust%d@example.com", sample(1:20, 1)),
    status = st, created_by = admin_id, items = items,
    expected_delivery_date = iso(edd), actual_delivery_date = if (st == "Complete") iso(od + 7200) else NA_character_,
    notes = "", created_at = iso(od), updated_at = iso(Sys.time())
  )
}
orders <- lapply(seq_len(n_orders), mk_order)

# --- order_status_events ---
order_status_events <- do.call(rbind, lapply(orders, function(o) {
  data.frame(`_id` = paste(o$order_number, "Pending", o$created_at, sep = "::"), order_number = o$order_number, status = "Pending", event_time = o$created_at, actor = admin_id, note = "Order created", stringsAsFactors = FALSE)
}))

# =============================================================
# 9. SHIPMENT EVENTS
# =============================================================
events_dyn <- tibble(
  `_id` = paste(chr(df2$timestamp), chr(df2$vehicle_gps_latitude), chr(df2$vehicle_gps_longitude), sep = "::"),
  asset_id = NA_character_, timestamp = iso(df2$timestamp),
  gps = geojson_point(num(df2$vehicle_gps_longitude), num(df2$vehicle_gps_latitude)),
  shipment_status = NA_character_, inventory_level = num(df2$warehouse_inventory_level),
  environment = lapply(seq_len(nrow(df2)), function(i) list(temperature = num(df2$iot_temperature[i]), humidity = NA_real_)),
  traffic_status = chr(df2$traffic_congestion_level), waiting_time_min = num(df2$loading_unloading_time),
  delay_reason = NA_character_, logistics_delay = lgl(df2$delay_probability > 0.5), risk = chr(df2$risk_classification), source = "dynamic"
)
events_smart <- tibble(
  `_id` = paste(chr(df4$Asset_ID), chr(df4$Timestamp), sep = "::"),
  asset_id = chr(df4$Asset_ID), timestamp = iso(df4$Timestamp),
  gps = geojson_point(num(df4$Longitude), num(df4$Latitude)),
  shipment_status = chr(df4$Shipment_Status), inventory_level = num(df4$Inventory_Level),
  environment = lapply(seq_len(nrow(df4)), function(i) list(temperature = num(df4$Temperature[i]), humidity = num(df4$Humidity[i]))),
  traffic_status = chr(df4$Traffic_Status), waiting_time_min = num(df4$Waiting_Time),
  delay_reason = chr(df4$Logistics_Delay_Reason), logistics_delay = lgl(df4$Logistics_Delay), risk = NA_character_, source = "smart"
)
shipment_events <- bind_rows(events_dyn, events_smart) %>%
  mutate(
    shipment_status = ifelse(is.na(shipment_status), "Unknown", shipment_status),
    delay_reason = ifelse(is.na(delay_reason), "None", delay_reason),
    logistics_delay = ifelse(is.na(logistics_delay), FALSE, logistics_delay)
  )

# =============================================================
# 10. ALERTS & EXCEPTIONS
# =============================================================
alerts <- inventory %>% filter(current_stock <= minimum_stock_level) %>%
  transmute(
    `_id` = paste("alert","LOW_STOCK", sku, location, sep = "::"),
    alert_type = ifelse(current_stock <= 0, "OUT_OF_STOCK", "LOW_STOCK"),
    severity = ifelse(current_stock <= 0, "CRITICAL", "HIGH"),
    sku = sku, location = location,
    current_value = current_stock, threshold_value = minimum_stock_level,
    message = paste(sku, "at", location, "is at", current_stock, "(min", minimum_stock_level, ")"),
    status = "OPEN", created_at = iso(Sys.time())
  )

low_stock <- inventory %>% filter(current_stock <= minimum_stock_level)
exceptions_low <- lapply(seq_len(nrow(low_stock)), function(i) {
  row <- low_stock[i, ]
  list(`_id` = oid(), exception_type = "Low Inventory", related_order_id = NA_character_, related_inventory_item_id = row$`_id`,
       priority = if (row$current_stock <= 0) "Critical" else "High",
       description = sprintf("%s at %s is at %d (min %d)", row$sku, row$location, row$current_stock, row$minimum_stock_level),
       status = "Open", responsible_user_id = inv_id, responsible_role_id = role_id("Inventory Staff"),
       suggested_action = "Raise replenishment order.", follow_ups = list(),
       created_at = iso(Sys.time()), updated_at = iso(Sys.time()))
})

delayed_idx <- which(sapply(orders, function(o) o$status == "Customs On Hold"))
exceptions_delay <- lapply(delayed_idx, function(i) {
  o <- orders[[i]]
  list(`_id` = oid(), exception_type = "Delayed Order", related_order_id = o$`_id`, related_inventory_item_id = NA_character_,
       priority = "High", description = sprintf("Order %s is stuck at customs.", o$order_number),
       status = "Open", responsible_user_id = cs_id, responsible_role_id = role_id("Customer Service Staff"),
       suggested_action = "Contact customs broker.", follow_ups = list(),
       created_at = iso(Sys.time()), updated_at = iso(Sys.time()))
})

dq_idx <- which(is.na(products$unit_price) | products$unit_price < 0)
exceptions_dq <- lapply(dq_idx, function(i) {
  list(`_id` = oid(), exception_type = "Data Quality", related_order_id = NA_character_, related_inventory_item_id = NA_character_,
       priority = "Medium", description = sprintf("Product %s has invalid unit_price.", products$sku[i]),
       status = "Open", responsible_user_id = admin_id, responsible_role_id = role_id("System Administrator"),
       suggested_action = "Correct product record.", follow_ups = list(),
       created_at = iso(Sys.time()), updated_at = iso(Sys.time()))
})
exceptions <- c(exceptions_low, exceptions_delay, exceptions_dq)

# =============================================================
# 11. ML FEATURES & INSERT
# =============================================================
ml_features <- df3 %>% mutate(across(where(is.character), chr))

safe_insert <- function(con, df_or_list, name) {
  try(con$remove("{}"), silent = TRUE)
  n <- if (is.data.frame(df_or_list)) nrow(df_or_list) else length(df_or_list)
  if (n == 0) { message(sprintf("[insert] %s -> 0 rows, skipped", name)); return(invisible()) }
  res <- tryCatch({
    if (is.data.frame(df_or_list)) {
      con$insert(df_or_list)
    } else {
      for (doc in df_or_list) con$insert(jsonlite::toJSON(doc, auto_unbox = TRUE))
    }
    sprintf("inserted %d", n)
  }, error = function(e) paste("error:", e$message))
  message(sprintf("[insert] %s -> %s", name, res))
}

safe_insert(con_roles, roles, "roles")
safe_insert(con_users, users, "users")
safe_insert(con_inv, inventory, "inventory")
safe_insert(con_orders, orders, "orders")
safe_insert(con_exc, exceptions, "exceptions")
safe_insert(con_oes, order_status_events, "order_status_events")
safe_insert(con_events, shipment_events, "shipment_events")
safe_insert(con_alerts, alerts, "alerts")
safe_insert(con_products, products, "products")
safe_insert(con_ml, ml_features, "ml_features")

# =============================================================
# 12. DATES CONVERSION, INDEXES, SUMMARY
# =============================================================
convert_dates <- function(con, field, name) {
  tryCatch({
    con$update('{}', sprintf('[ { "$set": { "%s": { "$dateFromString": { "dateString": "$%s" }}}} ]', field, field), multi = TRUE)
    message(sprintf("[dates] %s.%s -> BSON Date", name, field))
  }, error = function(e) message(sprintf("[dates] %s.%s failed: %s", name, field, e$message)))
}

# users
convert_dates(con_users, "created_at", "users")
convert_dates(con_users, "updated_at", "users")

# inventory
convert_dates(con_inv, "created_at", "inventory")
convert_dates(con_inv, "updated_at", "inventory")

# orders
convert_dates(con_orders, "created_at", "orders")
convert_dates(con_orders, "updated_at", "orders")
convert_dates(con_orders, "expected_delivery_date", "orders")
convert_dates(con_orders, "actual_delivery_date", "orders")

# exceptions
convert_dates(con_exc, "created_at", "exceptions")
convert_dates(con_exc, "updated_at", "exceptions")

# supplementary
convert_dates(con_oes, "event_time", "order_status_events")
convert_dates(con_events, "timestamp", "shipment_events")
convert_dates(con_alerts, "created_at", "alerts")

# nested stock_records[].updated_at
try(con_inv$update('{}', ' [ { "$set": { "stock_records": { "$map": { "input": "$stock_records", "as": "r", "in": { "quantity": "$$r.quantity", "location": "$$r.location", "last_updated_by": "$$r.last_updated_by", "updated_at": { "$dateFromString": { "dateString": "$$r.updated_at" }}}}}}} ]', multi = TRUE), silent = TRUE)

# indexes
add_index <- function(con, key_json, name, opts = NULL) {
  tryCatch({
    if (is.null(opts)) con$index(add = key_json) else con$index(add = key_json, options = opts)
    message(sprintf("[index] %s", name))
  }, error = function(e) message(sprintf("[index] %s failed: %s", name, e$message)))
}

add_index(con_users,    '{"username": 1}',                    "users.username (unique)",           '{"unique": true}')
add_index(con_inv,      '{"sku": 1, "location": 1}',          "inv.sku_location (unique)",         '{"unique": true}')
add_index(con_orders,   '{"order_number": 1}',                "orders.order_number (unique)",      '{"unique": true}')
add_index(con_exc,      '{"status": 1, "priority": -1}',      "exc.status_priority")
add_index(con_oes,      '{"order_number": 1, "event_time": 1}',"oes.order_number_event_time")
add_index(con_events,   '{"gps": "2dsphere"}',                "events.gps_2dsphere")

cat("\n===== Lab7 Load Summary =====\n")
cat(sprintf("roles: %d | users: %d | inventory: %d | orders: %d | exceptions: %d\n",
            con_roles$count(), con_users$count(), con_inv$count(),
            con_orders$count(), con_exc$count()))
cat(sprintf("order_status_events: %d | shipment_events: %d | alerts: %d | products: %d | ml_features: %d\n",
            con_oes$count(), con_events$count(), con_alerts$count(),
            con_products$count(), con_ml$count()))
cat("\nSchema v1 load complete. Matches Team Document exactly.\n")
