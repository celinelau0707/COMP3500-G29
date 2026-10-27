# Scripts

Helper and data-loading scripts for the project.

## Schema.R

The main data loader. Connects to MongoDB and (re)builds the `Schema` database:
roles, users, inventory, orders, exceptions, and the supporting collections.

- Reads connection settings from `.env` (`MONGO_USERNAME`, `MONGO_PASSWORD`,
  `MONGO_URI`, `MONGO_DB_NAME`) and the CSV folder from `BASE_PATH`.
- Seeds from the source CSV files and creates collection validators and indexes.
- Re-running it removes and re-inserts each collection, so it resets the data.

## generate_password_hash.py

Prints Werkzeug-format (scrypt) password hashes to paste into `Schema.R` when
the seeded account passwords change.

```bash
python scripts/generate_password_hash.py
```

## seed_data.py

Deprecated. Writes local JSON mock files (`data/roles.json`, `data/users.json`)
for early development. The Flask app does not read those files; MongoDB is the
source of truth, loaded by `Schema.R`.

## Test accounts

The seeded login accounts and passwords are listed in
[`docs/qa-test-accounts.md`](../docs/qa-test-accounts.md).
