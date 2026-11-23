import io
import frappe


# ---------------------------------------------------------------------------
# 20-column template for the custom Delivery Note Item import/export flow.
#
# Column order matches the business spec exactly.
# Fieldnames are the FINAL aligned names on Delivery Note Item.
#
# Key alignment changes vs old code:
#   "Cust PO No"              → custom_customer_order_number  (was: custom_cust_po_no)
#   "Customer Part No"        → customer_item_code             (standard DN Item field)
#   "Total Avilable quantity" → actual_qty                    (was: custom_total_available_quantity)
# ---------------------------------------------------------------------------
TEMPLATE_FIELDS = [
    ("Sales Order No",            "custom_sales_order_no"),
    ("Cust PO No",                "custom_customer_order_number"),
    ("Part No",                   "item_code"),
    ("Customer Item Code",         "customer_item_code"),
    ("Item Name",                 "item_name"),
    ("Quantity",                  "qty"),
    ("Rate",                      "rate"),
    ("Total Avilable quantity",   "actual_qty"),
    ("UnitWT (Kg)",               "custom_net_weight"),
    ("Net WT (Kg)",               "custom_net_wt"),
    ("Box No.",                   "custom_box_no"),
    ("Gross WT (Kg)",             "custom_gross_wt"),
    ("L (Inch)",                  "custom_l"),
    ("W (Inch)",                  "custom_w"),
    ("H (Inch)",                  "custom_h"),
    ("Box Type",                  "custom_box_type"),
    ("Vol. (CuFt)",               "custom_vol_cuft"),
    ("Vol. (CuMtr)",              "custom_vol_cumtr"),
    ("Doc Audit Qty",             "custom_doc_audit_qty"),
    ("Audit Remarks",             "custom_audit_remarks"),
    ("Sales Order Item ID",       "so_detail"),
]


@frappe.whitelist()
def get_delivery_note_custom_template(delivery_note=None):
    """
    Generate and return an XLSX template for Delivery Note Item bulk import/export.

    Row 1 → column labels  (human-readable, styled dark-blue)
    Row 2 → fieldnames     (machine-readable, styled mid-blue)
    Row 3+ → existing item data when `delivery_note` is provided and has rows.

    The file is returned as a direct download response.
    """
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
    except ImportError:
        frappe.throw("openpyxl is required. Run: pip install openpyxl")

    wb = Workbook()
    ws = wb.active
    ws.title = "Delivery Note Items"

    header_font    = Font(bold=True, color="FFFFFF")
    header_fill    = PatternFill(start_color="2E4057", end_color="2E4057", fill_type="solid")
    fieldname_fill = PatternFill(start_color="5B8DB8", end_color="5B8DB8", fill_type="solid")
    fieldname_font = Font(bold=False, color="FFFFFF")
    center_align   = Alignment(horizontal="center", vertical="center", wrap_text=True)

    labels     = [label     for label, _        in TEMPLATE_FIELDS]
    fieldnames = [fieldname for _, fieldname in TEMPLATE_FIELDS]

    ws.append(labels)       # Row 1 – human-readable labels
    ws.append(fieldnames)   # Row 2 – fieldnames for import

    for col_idx, _ in enumerate(TEMPLATE_FIELDS, start=1):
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

    # Fill existing item data when a saved Delivery Note name is supplied.
    # Gracefully skip if the document doesn't exist yet (new/unsaved doc).
    if delivery_note:
        try:
            dn = frappe.get_doc("Delivery Note", delivery_note)
            for item in dn.items:
                row = []
                for _, fn in TEMPLATE_FIELDS:
                    val = getattr(item, fn, None)
                    row.append("" if val is None else val)
                ws.append(row)
        except frappe.DoesNotExistError:
            pass  # Unsaved / new doc – return blank template with headers only

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    fname = (
        f"dn_items_{delivery_note}.xlsx"
        if delivery_note
        else "delivery_note_custom_template.xlsx"
    )
    frappe.response["filename"]    = fname
    frappe.response["filecontent"] = output.read()
    frappe.response["type"]        = "download"


# @frappe.whitelist()
# def import_delivery_note_items(delivery_note, file_url):
#     """
#     Import Delivery Note Item rows from the custom XLSX / CSV template.

#     STRATEGY: Clear and Rebuild.
#     The uploaded rows are the single source of truth for dn.items.
#     Rows absent from the upload are removed. Rows present are kept/created.

#     Row 1: labels      (ignored)
#     Row 2: fieldnames  (column-to-field mapping)
#     Row 3+: data rows  → become the complete new dn.items

#     For each uploaded row the matching existing DN item (by item_code, in order)
#     is used as the base so ERPNext-linked fields (warehouse, SO reference,
#     income account, etc.) are preserved. Template field values are applied on top.
#     If no existing item matches, a fresh child row is created.
#     """
#     import os
#     from collections import defaultdict

#     # ── Resolve file path ────────────────────────────────────────────────────
#     site_path = frappe.get_site_path()
#     if file_url.startswith("/files/"):
#         file_path = os.path.join(site_path, "public", file_url.lstrip("/"))
#     elif file_url.startswith("/private/files/"):
#         file_path = os.path.join(site_path, file_url.lstrip("/"))
#     else:
#         frappe.throw(f"Unsupported file URL format: {file_url}")

#     if not os.path.exists(file_path):
#         frappe.throw(f"File not found on disk: {file_path}")

#     # ── Read rows (XLSX or CSV) ──────────────────────────────────────────────
#     ext = os.path.splitext(file_url.lower())[1]
#     if ext in (".xlsx", ".xls"):
#         try:
#             from openpyxl import load_workbook
#         except ImportError:
#             frappe.throw("openpyxl is required. Run: pip install openpyxl")
#         wb   = load_workbook(file_path, data_only=True)
#         rows = list(wb.active.iter_rows(values_only=True))
#     elif ext == ".csv":
#         import csv
#         with open(file_path, newline="", encoding="utf-8-sig") as f:
#             rows = [tuple(r) for r in csv.reader(f)]
#     else:
#         frappe.throw(f"Unsupported file format '{ext}'. Upload a .xlsx or .csv file.")

#     if len(rows) < 3:
#         frappe.throw(
#             "The uploaded file must have at least 3 rows "
#             "(Row 1 = labels, Row 2 = fieldnames, Row 3+ = data)."
#         )

#     # ── Parse fieldnames from row 2 ──────────────────────────────────────────
#     fieldnames = [str(f).strip() if f is not None else None for f in rows[1]]

#     # Fields managed by Frappe / used only as match key — never set from template
#     SKIP_FIELDS = {"item_code", "name", "parent", "parenttype", "parentfield", "idx"}

#     # ── Parse all valid data rows upfront ────────────────────────────────────
#     parsed_rows = []
#     for data_row in rows[2:]:
#         if all(v is None or str(v).strip() == "" for v in data_row):
#             continue
#         row_data = {}
#         for col_idx, fn in enumerate(fieldnames):
#             if not fn or fn == "None":
#                 continue
#             row_data[fn] = data_row[col_idx] if col_idx < len(data_row) else None
#         item_code = str(row_data.get("item_code") or "").strip()
#         if not item_code:
#             continue
#         parsed_rows.append((item_code, row_data))

#     if not parsed_rows:
#         frappe.throw("No valid item rows found in the uploaded file.")

#     dn = frappe.get_doc("Delivery Note", delivery_note)
#     frappe.has_permission("Delivery Note", "write", dn, throw=True)

#     # ── Build lookup of existing items by item_code (ordered for duplicates) ─
#     existing_map = defaultdict(list)
#     for item in dn.items:
#         existing_map[str(item.item_code).strip()].append(item)

#     # ── Clear child table and rebuild from uploaded rows ─────────────────────
#     dn.items = []
#     usage_counter = defaultdict(int)

#     for item_code, row_data in parsed_rows:
#         candidates = existing_map.get(item_code, [])
#         idx = usage_counter[item_code]
#         usage_counter[item_code] += 1

#         if idx < len(candidates):
#             # Base the new row on the existing DN item to preserve linked fields
#             base = candidates[idx].as_dict()
#             base.pop("name", None)
#             base.pop("idx", None)
#             new_item = dn.append("items", base)
#         else:
#             # No existing row for this item_code — create a fresh child row
#             new_item = dn.append("items", {"item_code": item_code})

#         # Apply uploaded field values on top (skip identity/protected fields)
#         for fn, value in row_data.items():
#             if fn in SKIP_FIELDS:
#                 continue
#             if not hasattr(new_item, fn):
#                 continue
#             setattr(new_item, fn, None if (value is None or str(value).strip() == "") else value)

#     total = len(parsed_rows)
#     dn.save(ignore_permissions=True)
#     frappe.db.commit()

#     return {
#         "total":   total,
#         "message": f"Successfully imported {total} item row(s) into {delivery_note}. Delivery Note items replaced.",
#     }



@frappe.whitelist()
def import_delivery_note_items(delivery_note, file_url):
    """
    Import Delivery Note Item rows from the custom XLSX / CSV template.

    STRATEGY: Clear and Rebuild.
    The uploaded rows are the single source of truth for dn.items.
    Rows absent from the upload are removed. Rows present are kept/created.

    Row 1: labels      (ignored)
    Row 2: fieldnames  (column-to-field mapping)
    Row 3+: data rows  → become the complete new dn.items

    For each uploaded row the matching existing DN item (by item_code, in order)
    is used as the base so ERPNext-linked fields (warehouse, SO reference,
    income account, etc.) are preserved. Template field values are merged on top
    BEFORE appending so Frappe picks up all values correctly on save().
    """
    import os
    from collections import defaultdict

    # ── Resolve file path ────────────────────────────────────────────────────
    site_path = frappe.get_site_path()
    if file_url.startswith("/files/"):
        file_path = os.path.join(site_path, "public", file_url.lstrip("/"))
    elif file_url.startswith("/private/files/"):
        file_path = os.path.join(site_path, file_url.lstrip("/"))
    else:
        frappe.throw(f"Unsupported file URL format: {file_url}")

    if not os.path.exists(file_path):
        frappe.throw(f"File not found on disk: {file_path}")

    # ── Read rows (XLSX or CSV) ──────────────────────────────────────────────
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

    # ── Parse fieldnames from row 2 ──────────────────────────────────────────
    fieldnames = [str(f).strip() if f is not None else None for f in rows[1]]

    # Fields managed by Frappe / used only as match key — never overwrite from template
    SKIP_FIELDS = {"item_code", "name", "parent", "parenttype", "parentfield", "idx"}

    # ── Parse all valid data rows upfront ────────────────────────────────────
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

    dn = frappe.get_doc("Delivery Note", delivery_note)
    frappe.has_permission("Delivery Note", "write", dn, throw=True)

    # ── Resolve every row's Sales Order line from its "Sales Order Item ID" ──
    # so_detail (Sales Order Item ID) is the ONLY reliable key: one item code can
    # be pending on several Sales Orders. The Sales Order / PO of a row is always
    # taken from the Sales Order line that so_detail points to — never from an
    # existing DN row that merely shares the item code.
    so_details = list({str(r.get("so_detail") or "").strip() for _, r in parsed_rows} - {""})
    so_lines = {}
    if so_details:
        for d in frappe.db.sql(
            """
            select soi.name, soi.parent, soi.item_code, so.docstatus, so.po_no
            from `tabSales Order Item` soi
            join `tabSales Order` so on so.name = soi.parent
            where soi.name in %(names)s
            """,
            {"names": so_details},
            as_dict=True,
        ):
            so_lines[d.name] = d

    errors = []
    for row_no, (item_code, row_data) in enumerate(parsed_rows, start=3):
        so_detail   = str(row_data.get("so_detail") or "").strip()
        so_name     = str(row_data.get("custom_sales_order_no") or "").strip()
        customer_po = str(row_data.get("custom_customer_order_number") or "").strip()
        line = so_lines.get(so_detail)

        problem = None
        if not so_detail:
            problem = "Sales Order Item ID is empty"
        elif not line:
            problem = f"Sales Order Item ID {so_detail} does not exist"
        elif line.docstatus != 1:
            problem = f"Sales Order {line.parent} is not submitted"
        elif line.item_code != item_code:
            problem = f"Sales Order Item ID {so_detail} belongs to item {line.item_code}, not {item_code}"
        elif so_name and so_name != line.parent:
            problem = f"Sales Order Item ID {so_detail} belongs to {line.parent}, but the sheet says {so_name}"
        elif customer_po and line.po_no and customer_po != str(line.po_no).strip():
            problem = f"Cust PO No {customer_po} does not match {line.parent} PO {line.po_no}"

        if problem:
            errors.append((row_no, item_code, so_name, customer_po, problem))

    # All-or-nothing: never save a partial item table.
    if errors:
        html = (
            "<p>Nothing was imported. Please correct these rows in the sheet and upload again:</p>"
            '<div style="max-height:300px; overflow:auto;">'
            '<table class="table table-bordered table-sm" style="font-size:12px;">'
            "<thead><tr><th>Sheet Row</th><th>Part No</th><th>Sales Order</th>"
            "<th>Cust PO No</th><th>Problem</th></tr></thead><tbody>"
        )
        for row_no, item_code, so_name, customer_po, problem in errors:
            html += (
                f"<tr><td>{row_no}</td><td>{frappe.utils.escape_html(item_code)}</td>"
                f"<td>{frappe.utils.escape_html(so_name)}</td>"
                f"<td>{frappe.utils.escape_html(customer_po)}</td>"
                f"<td>{frappe.utils.escape_html(problem)}</td></tr>"
            )
        html += "</tbody></table></div>"
        frappe.throw(html, title="Delivery Note Upload: Sales Order mismatch")

    # ── Existing DN rows: matched by so_detail first, item_code only as fallback
    existing_by_so_detail = defaultdict(list)
    existing_by_item = defaultdict(list)
    for item in dn.items:
        existing_by_so_detail[str(item.so_detail or "").strip()].append(item)
        existing_by_item[str(item.item_code).strip()].append(item)
    used = set()

    def take(candidates):
        for c in candidates:
            if c.name not in used:
                used.add(c.name)
                return c
        return None

    # ── Clear child table and rebuild from uploaded rows ─────────────────────
    dn.items = []
    for item_code, row_data in parsed_rows:
        so_detail = str(row_data.get("so_detail") or "").strip()
        line = so_lines[so_detail]

        base_row = take(existing_by_so_detail.get(so_detail, [])) or take(existing_by_item.get(item_code, []))
        if base_row:
            # Reuse warehouse / rate / accounts etc. from an existing row
            new_row = base_row.as_dict()
            new_row.pop("name", None)
            new_row.pop("idx", None)
        else:
            new_row = {"item_code": item_code}

        for fn, value in row_data.items():
            if fn in SKIP_FIELDS:
                continue
            new_row[fn] = None if (value is None or str(value).strip() == "") else value

        # Sales Order linkage always comes from the Sales Order line itself.
        new_row["so_detail"]                    = line.name
        new_row["against_sales_order"]          = line.parent
        new_row["custom_sales_order_no"]        = line.parent
        new_row["custom_customer_order_number"] = line.po_no
        dn.append("items", new_row)

    total = len(dn.items)
    dn.save(ignore_permissions=True)
    frappe.db.commit()

    return {
        "total":   total,
        "message": f"Successfully imported {total} item row(s) into {delivery_note}.",
    }
