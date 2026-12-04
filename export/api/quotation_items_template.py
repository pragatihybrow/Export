import frappe

from export.api.so_items_template import build_items_template, parse_items_file

# Quotation Item bulk import/export template (same approach as Sales Order).
# Item Name, Description and HSN/SAC are intentionally NOT in the template:
# they are filled from the Item master on save, so users only enter the Item Code.
TEMPLATE_FIELDS = [
    ("Item Code",         "item_code"),
    ("Delivery",          "custom_delivery"),
    ("Qty",               "qty"),
    ("UOM",               "uom"),
    ("Rate",              "rate"),
    ("Amount",            "amount"),
    ("Additional Notes",  "additional_notes"),
    ("Warehouse",         "warehouse"),
]


@frappe.whitelist()
def get_quotation_items_template(quotation=None):
    build_items_template("Quotation", quotation, TEMPLATE_FIELDS, "Quotation Items", "quotation_items")


ITEM_MASTER_FIELDS = ["item_name", "description", "gst_hsn_code", "item_group", "brand", "stock_uom"]


@frappe.whitelist()
def parse_quotation_items(file_url):
    """
    Read the uploaded template and return the rows for the Quotation items table,
    WITHOUT saving anything. Works for new (unsaved) Quotations too: the browser
    puts these rows into the table and the user saves as usual.
    Item Name / Description / HSN / UOM come from the Item master.
    """
    from datetime import date, datetime

    frappe.has_permission("Quotation", "create", throw=True)

    meta = frappe.get_meta("Quotation Item")
    allowed = {fn for _, fn in TEMPLATE_FIELDS}
    out, missing = [], []

    for item_code, row_data in parse_items_file(file_url):
        item = frappe.db.get_value("Item", item_code, ITEM_MASTER_FIELDS, as_dict=True)
        if not item:
            missing.append(item_code)
            continue

        row = {"item_code": item_code, **item}
        for fn, value in row_data.items():
            if fn not in allowed or fn == "item_code" or not meta.has_field(fn):
                continue
            if value is None or str(value).strip() == "":
                continue
            df = meta.get_field(fn)
            if isinstance(value, (date, datetime)) and df.fieldtype not in ("Date", "Datetime"):
                value = frappe.utils.formatdate(value)
            row[fn] = value

        row["uom"] = row.get("uom") or item.stock_uom
        if row["uom"] == item.stock_uom:
            row["conversion_factor"] = 1
        else:
            row["conversion_factor"] = frappe.db.get_value(
                "UOM Conversion Detail", {"parent": item_code, "uom": row["uom"]}, "conversion_factor"
            ) or 1
        out.append(row)

    if missing:
        frappe.throw("These Item Codes were not found in the Item master: {0}".format(", ".join(missing)))

    return out
