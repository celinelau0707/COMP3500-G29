import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.roles import canonical_role_name, role_has_capability


def test_operations_manager_can_assign_exceptions():
    assert role_has_capability("Operations Manager", "assign_exceptions") is True


def test_inventory_staff_cannot_assign_exceptions():
    assert role_has_capability("Inventory Staff", "assign_exceptions") is False


def test_customer_service_cannot_manage_users():
    assert role_has_capability("Customer Service Staff", "manage_users") is False


def test_admin_can_manage_users():
    assert role_has_capability("System Administrator", "manage_users") is True


def test_role_name_variants_are_normalized():
    assert canonical_role_name("Inventory / Warehouse Staff") == "Inventory Staff"
    assert canonical_role_name("Customer Service") == "Customer Service Staff"
