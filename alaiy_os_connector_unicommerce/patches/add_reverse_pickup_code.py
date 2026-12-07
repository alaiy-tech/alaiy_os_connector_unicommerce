"""Adds the Reverse Pickup Code to the Sales Order and has the order-details fill fetch it again.

A customer return carries a reverse pickup code in Unicommerce; an RTO does not. The code was never stored,
so a customer return that had not yet been credited could not be told from an RTO. The field is filled by the
hourly order-details fill, which re-reads every order that has no details stamp, so the stamp is cleared on
orders whose shipment is on a return status. They refill a batch at a time over the following hours.

Idempotent -- safe to re-run.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from alaiy_os_connector_unicommerce.unicommerce.constants import ORDER_SHIPMENT_STATUS_FIELD
from alaiy_os_connector_unicommerce.unicommerce.order.details import (
    DETAILS_SYNCED_FIELD,
    custom_field_defs,
)

FIELD = "unicommerce_reverse_pickup_code"
BATCH = 200
RETURN_STATUSES = ("RETURN_EXPECTED", "RETURNED", "RETURN_ACKNOWLEDGED")


def execute():
    create_custom_fields({"Sales Order": [d for d in custom_field_defs()["Sales Order"] if d["fieldname"] == FIELD]}, update=False)
    frappe.db.add_index("Sales Order", [FIELD])
    names = frappe.db.sql_list(
        f"""
        SELECT name FROM `tabSales Order`
        WHERE docstatus = 1 AND `{ORDER_SHIPMENT_STATUS_FIELD}` IN %(statuses)s
        """,
        {"statuses": RETURN_STATUSES},
    )
    # Small committed batches so row locks are held briefly while the site is serving requests.
    for start in range(0, len(names), BATCH):
        frappe.db.sql(
            f"UPDATE `tabSales Order` SET `{DETAILS_SYNCED_FIELD}` = NULL WHERE name IN %(names)s",
            {"names": names[start : start + BATCH]},
        )
        frappe.db.commit()
