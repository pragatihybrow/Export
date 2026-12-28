import io
import frappe


# ---------------------------------------------------------------------------
# Template fields for Sales Order Item bulk import/export.
# Excluded: read-only CIF calculated fields (custom_cif_unit_price*,
#           custom___cif_total_amount*, custom__cif_total_amount*),
#           internal tracking field (custom_row_uid).
# ---------------------------------------------------------------------------
# Item Name, Description and HSN/SAC are intentionally NOT in the template:
# they are filled from the Item master on save, so users only enter the Item Code.
TEMPLATE_FIELDS = [
    ("Item Code",              "item_code"),
    ("Delivery Date",          "delivery_date"),
    ("Qty",                    "qty"),
    ("UOM",                    "uom"),
    ("List Price",             "price_list_rate"),
    ("Discount %",             "discount_percentage"),
    ("Discount Price",         "rate"),
    ("Amount",                 "amount"),
    ("Additional Notes",       "additional_notes"),
    ("Warehouse",              "warehouse"),
    ("Freight & Insurance %",  "custom_freight__insurance_"),
    ("Duty Drawback",          "custom_duty_drawback"),
    ("Net Weight (Kg)",        "custom_net_weight"),
]


@frappe.whitelist()
def get_so_items_template(sales_order=None):
    build_items_template("Sales Order", sales_order, TEMPLATE_FIELDS, "SO Items", "so_items")


def build_items_template(doctype, docname, template_fields, sheet_title, file_prefix):
    """
    Generate and return an XLSX template for item-table bulk import/export
    (shared by Sales Order and Quotation).

    Row 1 → column labels  (human-readable, styled dark-blue)
    Row 2 → fieldnames     (machine-readable, styled mid-blue)
    Row 3+ → existing item data when `docname` is provided.
    """
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
    except ImportError:
        frappe.throw("openpyxl is required. Run: pip install openpyxl")

    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title

    header_font    = Font(bold=True, color="FFFFFF")
    header_fill    = PatternFill(start_color="2E4057", end_color="2E4057", fill_type="solid")
    fieldname_fill = PatternFill(start_color="5B8DB8", end_color="5B8DB8", fill_type="solid")
    fieldname_font = Font(bold=False, color="FFFFFF")
    center_align   = Alignment(horizontal="center", vertical="center", wrap_text=True)

    labels     = [label     for label, _        in template_fields]
    fieldnames = [fieldname for _, fieldname in template_fields]

    ws.append(labels)
    ws.append(fieldnames)

    for col_idx, _ in enumerate(template_fields, start=1):
        cell_label = ws.cell(row=1, column=col_idx)
        cell_label.font      = header_font
        cell_label.fill      = header_fill
        cell_label.alignment = center_align

        cell_field = ws.cell(row=2, column=col_idx)
        cell_field.font      = fieldname_font
        cell_field.fill      = fieldname_fill
        cell_field.alignment = center_align

        max_len = max(len(labels[col_idx - 1]), len(fieldnames[col_idx - 1]))
        ws.column_dimensions[
            ws.cell(row=1, column=col_idx).column_letter
        ].width = max(14, min(max_len + 2, 40))

    ws.row_dimensions[1].height = 30
    ws.row_dimensions[2].height = 22

    if docname:
        try:
            so = frappe.get_doc(doctype, docname)
            for item in (so.items or []):
                row = []
                for _, fn in template_fields:
                    val = getattr(item, fn, None)
                    row.append("" if val is None else val)
                ws.append(row)
        except frappe.DoesNotExistError:
            pass

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    fname = (
        f"{file_prefix}_{docname}.xlsx"
        if docname
        else f"{file_prefix}_template.xlsx"
    )
    frappe.response["filename"]    = fname
    frappe.response["filecontent"] = output.read()
    frappe.response["type"]        = "download"


@frappe.whitelist()
def import_so_items(sales_order, file_url):
    return import_items("Sales Order", sales_order, file_url)


SKIP_FIELDS = {"item_code", "name", "parent", "parenttype", "parentfield", "idx"}


def _is_blank(value):
    return value is None or str(value).strip() == ""


def apply_list_price_discount(row):
    """
    Make List Price / Discount % / Discount Price (rate) consistent in one parsed row.
      - List Price + Discount %          -> rate = List Price x (1 - Discount % / 100)
      - List Price + rate, no Discount % -> Discount % worked out from the two
      - List Price only                  -> rate = List Price, Discount % = 0
      - no List Price                    -> row left as it is (old behaviour)
    `row` is a {fieldname: value} dict; it is updated in place.
    """
    from frappe.utils import flt

    if _is_blank(row.get("price_list_rate")):
        return row

    price_list_rate = flt(row["price_list_rate"])
    row["price_list_rate"] = price_list_rate

    if not _is_blank(row.get("discount_percentage")):
        discount = flt(row["discount_percentage"])
        if discount < 0 or discount > 100:
            frappe.throw(
                f"Discount % must be between 0 and 100 (got {row['discount_percentage']}) "
                f"for Item Code {row.get('item_code') or ''}.",
                title="Invalid Discount %",
            )
        rate = flt(price_list_rate * (1 - discount / 100.0), 2)
    elif not _is_blank(row.get("rate")) and price_list_rate:
        rate = flt(row["rate"])
        discount = flt((1 - rate / price_list_rate) * 100.0, 6)
    else:
        discount = 0.0
        rate = price_list_rate

    row["discount_percentage"] = discount
    row["rate"] = rate
    row["discount_amount"] = flt(price_list_rate - rate, 2)
    return row


def to_date(value):
    """
    Template date cell -> 'YYYY-MM-DD'.
    Real Excel dates come as datetime. Text dates (CSV, or a text cell) are read
    in the system date format (e.g. dd-mm-yyyy) - frappe.utils.getdate alone
    reads "06-01-2027" month-first (1 June instead of 6 Jan).
    """
    import datetime

    if isinstance(value, (datetime.datetime, datetime.date)):
        return frappe.utils.getdate(value).isoformat()

    text = str(value).strip()
    try:
        return datetime.date.fromisoformat(text[:10]).isoformat()
    except ValueError:
        pass

    fmt = (frappe.db.get_default("date_format") or "dd-mm-yyyy").lower()
    py_fmt = fmt.replace("yyyy", "%Y").replace("dd", "%d").replace("mm", "%m")
    for f in (py_fmt, py_fmt.replace("-", "/"), py_fmt.replace("/", "-"), py_fmt.replace("-", ".")):
        try:
            return datetime.datetime.strptime(text, f).date().isoformat()
        except ValueError:
            continue

    frappe.throw(f"Could not read date '{text}'. Use the format {fmt}.", title="Invalid Date")


@frappe.whitelist()
def parse_so_items(file_url):
    """
    Read the items template WITHOUT touching any Sales Order.
    Used for a new (unsaved) Sales Order: the rows are returned to the browser
    and added to the form there, so the user can upload before the first save.
    """
    frappe.has_permission("Sales Order", "create", throw=True)

    parsed_rows = parse_items_file(file_url)

    missing = sorted({code for code, _ in parsed_rows if not frappe.db.exists("Item", code)})
    if missing:
        frappe.throw(
            "These Item Codes were not found in the Item master: " + ", ".join(missing),
            title="Unknown Item Codes",
        )

    meta = frappe.get_meta("Sales Order Item")
    result = []
    for item_code, row_data in parsed_rows:
        row = {"item_code": item_code}
        for fn, value in row_data.items():
            if fn in SKIP_FIELDS or not meta.has_field(fn):
                continue
            if value is None or str(value).strip() == "":
                continue
            if meta.get_field(fn).fieldtype == "Date":
                value = to_date(value)
            row[fn] = value
        apply_list_price_discount(row)
        # the form works discount_amount out itself from List Price / Discount %
        row.pop("discount_amount", None)
        result.append(row)

    return result


def parse_items_file(file_url):
    """
    Read the uploaded XLSX / CSV template.
    Row 1: labels (ignored), Row 2: fieldnames, Row 3+: data.
    Returns [(item_code, {fieldname: value, ...}), ...].
    """
    import os

    site_path = frappe.get_site_path()
    if file_url.startswith("/files/"):
        file_path = os.path.join(site_path, "public", file_url.lstrip("/"))
    elif file_url.startswith("/private/files/"):
        file_path = os.path.join(site_path, file_url.lstrip("/"))
    else:
        frappe.throw(f"Unsupported file URL format: {file_url}")

    if not os.path.exists(file_path):
        frappe.throw(f"File not found on disk: {file_path}")

    ext = os.path.splitext(file_url.lower())[1]
    if ext in (".xlsx", ".xls"):
        try:
            from openpyxl import load_workbook
        except ImportError:
            frappe.throw("openpyxl is required. Run: pip install openpyxl")
        wb   = load_workbook(file_path, data_only=True)
        rows = list(wb.active.iter_rows(values_only=True))
    elif ext == ".csv":
        import csv
        with open(file_path, newline="", encoding="utf-8-sig") as f:
            rows = [tuple(r) for r in csv.reader(f)]
    else:
        frappe.throw(f"Unsupported file format '{ext}'. Upload a .xlsx or .csv file.")

    if len(rows) < 3:
        frappe.throw(
            "The uploaded file must have at least 3 rows "
            "(Row 1 = labels, Row 2 = fieldnames, Row 3+ = data)."
        )

    fieldnames = [str(f).strip() if f is not None else None for f in rows[1]]

    parsed_rows = []
    for data_row in rows[2:]:
        if all(v is None or str(v).strip() == "" for v in data_row):
            continue
        row_data = {}
        for col_idx, fn in enumerate(fieldnames):
            if not fn or fn == "None":
                continue
            row_data[fn] = data_row[col_idx] if col_idx < len(data_row) else None
        item_code = str(row_data.get("item_code") or "").strip()
        if not item_code:
            continue
        parsed_rows.append((item_code, row_data))

    if not parsed_rows:
        frappe.throw("No valid item rows found in the uploaded file.")

    return parsed_rows


def import_items(doctype, docname, file_url):
    """
    Import item rows (Sales Order / Quotation) from the custom XLSX / CSV template.

    STRATEGY: Clear and Rebuild.
    Uploaded rows are the single source of truth for so.items.

    Row 1: labels      (ignored)
    Row 2: fieldnames  (column-to-field mapping)
    Row 3+: data rows  → become the complete new so.items

    Existing rows are matched by item_code to preserve linked fields
    (warehouse, SO reference, etc.). Template values are applied on top.
    """
    from collections import defaultdict

    parsed_rows = parse_items_file(file_url)

    so = frappe.get_doc(doctype, docname)
    frappe.has_permission(doctype, "write", so, throw=True)

    existing_map = defaultdict(list)
    for item in (so.items or []):
        existing_map[str(item.item_code).strip()].append(item)

    so.items = []
    usage_counter = defaultdict(int)

    for item_code, row_data in parsed_rows:
        candidates = existing_map.get(item_code, [])
        idx = usage_counter[item_code]
        usage_counter[item_code] += 1

        if idx < len(candidates):
            base = candidates[idx].as_dict()
            base.pop("name", None)
            base.pop("idx", None)
            new_item = so.append("items", base)
        else:
            new_item = so.append("items", {"item_code": item_code})

        apply_list_price_discount(row_data)
        for fn, value in row_data.items():
            if fn in SKIP_FIELDS:
                continue
            if not hasattr(new_item, fn):
                continue
            df = new_item.meta.get_field(fn)
            if df and df.fieldtype == "Date" and value is not None and str(value).strip() != "":
                value = to_date(value)
            setattr(new_item, fn, None if (value is None or str(value).strip() == "") else value)

    total = len(parsed_rows)
    so.save(ignore_permissions=True)
    frappe.db.commit()

    return {
        "total":   total,
        "message": f"Successfully imported {total} item row(s) into {docname}. {doctype} items replaced.",
    }
