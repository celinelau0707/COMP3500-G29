"""Role names and access capabilities.

The roles collection stores each role with a ``role_name``. Route decorators
and templates decide access through small capability keys, so page visibility
and server-side guards always agree.
"""

ADMINISTRATOR = "System Administrator"
OPERATIONS_MANAGER = "Operations Manager"
INVENTORY_STAFF = "Inventory Staff"
CUSTOMER_SERVICE_STAFF = "Customer Service Staff"

# Some seeds and docs spell a couple of roles differently, so accept every
# common variant when matching role names.
INVENTORY_ROLE_NAMES = (
    "Inventory Staff",
    "Inventory / Warehouse Staff",
    "Inventory/Warehouse Staff",
    "Warehouse Staff",
)
CUSTOMER_SERVICE_ROLE_NAMES = (
    "Customer Service Staff",
    "Customer Service",
)

# Capability -> the role names that hold it.
ROLE_CAPABILITIES = {
    "manage_users": (ADMINISTRATOR,),
    "assign_exceptions": (OPERATIONS_MANAGER,),
    "view_dashboard": (
        ADMINISTRATOR,
        OPERATIONS_MANAGER,
    ) + INVENTORY_ROLE_NAMES + CUSTOMER_SERVICE_ROLE_NAMES,
    "view_orders": (OPERATIONS_MANAGER,) + CUSTOMER_SERVICE_ROLE_NAMES,
    "view_inventory": (OPERATIONS_MANAGER,) + INVENTORY_ROLE_NAMES,
    "view_exceptions": (
        OPERATIONS_MANAGER,
    ) + INVENTORY_ROLE_NAMES + CUSTOMER_SERVICE_ROLE_NAMES,
}


def role_has_capability(role_name, capability):
    """Return True when role_name holds the given capability."""
    role_name = (role_name or "").strip()
    return role_name in ROLE_CAPABILITIES.get(capability, ())


def canonical_role_name(role_name):
    """Collapse role-name variants to a single display label."""
    role_name = (role_name or "").strip()
    if role_name in INVENTORY_ROLE_NAMES:
        return INVENTORY_STAFF
    if role_name in CUSTOMER_SERVICE_ROLE_NAMES:
        return CUSTOMER_SERVICE_STAFF
    return role_name or "Unassigned"
