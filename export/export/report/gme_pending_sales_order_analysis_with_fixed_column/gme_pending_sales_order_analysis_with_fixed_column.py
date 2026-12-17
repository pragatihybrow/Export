# GME-Pending Sales Order Analysis with Fixed Column
#
# Separate report for GME ("Sales Order Item Close Analysis" is not changed).
# Replaces the client's Custom Report of the same name (same columns), plus:
#   - lines with Qty to Deliver = 0 are not shown
#   - Pending Amount (Order Currency): the Pending Amount in the SO currency (e.g. USD)

import frappe
from frappe import _
from frappe.utils import date_diff, flt


def execute(filters=None):
    if not filters:
        return [], []

    validate_filters(filters)
    return get_columns(), get_data(filters)


def validate_filters(filters):
    from_date, to_date = filters.get("from_date"), filters.get("to_date")
    if not from_date or not to_date:
        frappe.throw(_("From and To Dates are required."))
    if date_diff(to_date, from_date) < 0:
        frappe.throw(_("To Date cannot be before From Date."))


def get_conditions(filters):
    conditions = " and so.transaction_date between %(from_date)s and %(to_date)s"
    if filters.get("company"):
        conditions += " and so.company = %(company)s"
    if filters.get("sales_order"):
        conditions += " and so.name in %(sales_order)s"
    if filters.get("customer"):
        conditions += " and so.customer = %(customer)s"
    if filters.get("status"):
        conditions += " and so.status in %(status)s"
    if filters.get("warehouse"):
        conditions += " and soi.warehouse = %(warehouse)s"
    return conditions


def get_data(filters):
    data = frappe.db.sql(
        f"""
        SELECT
            so.name as sales_order,
            so.transaction_date,
            so.status, so.customer,
            soi.item_code, soi.description,
            so.po_no, so.po_date,
            soi.rate, so.currency, so.conversion_rate,
            soi.qty, soi.delivered_qty,
            (soi.qty - soi.delivered_qty) as pending_qty,
            (soi.base_amount - (soi.billed_amt * IFNULL(so.conversion_rate, 1))) as pending_amount,
            (soi.amount - soi.billed_amt) as pending_amount_order_currency,
            soi.delivery_date,
            IF(so.status in ('Completed', 'To Bill'), 0,
               DATEDIFF(CURRENT_DATE, soi.delivery_date)) as delay,
            soi.custom_item_closed as item_closed,
            (
                SELECT GROUP_CONCAT(DISTINCT dni.parent ORDER BY dni.parent SEPARATOR ', ')
                FROM `tabDelivery Note Item` dni
                WHERE dni.so_detail = soi.name and dni.docstatus = 1
            ) as delivery_notes,
            (
                SELECT GROUP_CONCAT(DISTINCT sii.parent ORDER BY sii.parent SEPARATOR ', ')
                FROM `tabSales Invoice Item` sii
                WHERE sii.so_detail = soi.name and sii.docstatus = 1
            ) as sales_invoices,
            so.company
        FROM
            `tabSales Order` so
            INNER JOIN `tabSales Order Item` soi ON soi.parent = so.name
        WHERE
            so.docstatus = 1
            and so.status not in ('Stopped', 'On Hold')
            and (soi.qty - soi.delivered_qty) > 0
            {get_conditions(filters)}
        ORDER BY so.transaction_date ASC, so.name ASC, soi.idx ASC
    """,
        filters,
        as_dict=1,
    )

    item_status = filters.get("item_status")
    result = []
    for row in data:
        # Closed = the item or the whole order is closed; everything else is Open
        row.item_status = "Closed" if row.item_closed or row.status == "Closed" else "Open"
        if item_status and row.item_status not in item_status:
            continue
        row.delay = max(flt(row.delay), 0)
        result.append(row)

    return result


def get_columns():
    return [
        {"label": _("Sales Order"), "fieldname": "sales_order", "fieldtype": "Link", "options": "Sales Order", "width": 160},
        {"label": _("Date"), "fieldname": "transaction_date", "fieldtype": "Date", "width": 100},
        {"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 130},
        {"label": _("Customer"), "fieldname": "customer", "fieldtype": "Link", "options": "Customer", "width": 130},
        {"label": _("Item Code"), "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 100},
        {"label": _("Description"), "fieldname": "description", "fieldtype": "Small Text", "width": 100},
        {"label": _("Customer's Purchase Order"), "fieldname": "po_no", "fieldtype": "Data", "width": 100},
        {"label": _("Customer's Purchase Order Date"), "fieldname": "po_date", "fieldtype": "Date", "width": 100},
        {"label": _("Rate (Order Currency)"), "fieldname": "rate", "fieldtype": "Currency", "options": "currency", "width": 130},
        {"label": _("Currency"), "fieldname": "currency", "fieldtype": "Link", "options": "Currency", "width": 80},
        {"label": _("Exchange Rate"), "fieldname": "conversion_rate", "fieldtype": "Float", "width": 100},
        {"label": _("Qty"), "fieldname": "qty", "fieldtype": "Float", "width": 100},
        {"label": _("Delivered Qty"), "fieldname": "delivered_qty", "fieldtype": "Float", "width": 110},
        {"label": _("Qty to Deliver"), "fieldname": "pending_qty", "fieldtype": "Float", "width": 110},
        {
            "label": _("Pending Amount"),
            "fieldname": "pending_amount",
            "fieldtype": "Currency",
            "options": "Company:company:default_currency",
            "width": 130,
        },
        {
            "label": _("Pending Amount (Order Currency)"),
            "fieldname": "pending_amount_order_currency",
            "fieldtype": "Currency",
            "options": "currency",
            "width": 150,
        },
        {"label": _("Delivery Date"), "fieldname": "delivery_date", "fieldtype": "Date", "width": 110},
        {"label": _("Delay (in Days)"), "fieldname": "delay", "fieldtype": "Int", "width": 100},
        {"label": _("Delivery Notes"), "fieldname": "delivery_notes", "fieldtype": "Data", "width": 180},
        {"label": _("Sales Invoices"), "fieldname": "sales_invoices", "fieldtype": "Data", "width": 180},
        {"label": _("Item Status"), "fieldname": "item_status", "fieldtype": "Data", "width": 100},
    ]
