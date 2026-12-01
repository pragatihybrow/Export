frappe.ui.form.on("Quotation", {
	setup(frm) {
		frm.set_query("custom_transporter", {
			filters: {
				is_transporter: 1,
			},
		});
	},

	validate(frm) {
		// Rows added through the grid "Upload" (bulk edit CSV) skip the item_code
		// trigger, so Item Name / Description / HSN etc. stay blank and save fails
		// with "Item Name is required". Fill ONLY blank fields from the Item master;
		// uploaded values (rate, qty, discount...) are never overwritten.
		return fill_blank_item_details(frm);
	},

	custom_bank_account(frm) {
		// fetch_from only supports a single hop (link_field.target_field), so the
		// SWIFT number one link further away (Bank Account -> Bank -> swift_number)
		// can't be pulled with a dotted fetch_from chain - fetch it manually here.
		if (!frm.doc.custom_bank_account) {
			frm.set_value("custom_swift_code", "");
			return;
		}
		frappe.db.get_value("Bank Account", frm.doc.custom_bank_account, "bank").then((r) => {
			let bank = r.message && r.message.bank;
			if (!bank) {
				frm.set_value("custom_swift_code", "");
				return;
			}
			frappe.db.get_value("Bank", bank, "swift_number").then((r2) => {
				frm.set_value("custom_swift_code", (r2.message && r2.message.swift_number) || "");
			});
		});
	},
});

const ITEM_FIELDS_TO_FILL = ["item_name", "description", "item_group", "brand", "gst_hsn_code", "stock_uom"];

async function fill_blank_item_details(frm) {
	const rows = (frm.doc.items || []).filter(
		(r) => r.item_code && ITEM_FIELDS_TO_FILL.some((f) => !r[f])
	);
	if (!rows.length) return;

	const codes = [...new Set(rows.map((r) => r.item_code))];
	const items = await frappe.db.get_list("Item", {
		filters: { name: ["in", codes] },
		fields: ["name", ...ITEM_FIELDS_TO_FILL],
		limit: codes.length,
	});
	const by_code = {};
	items.forEach((i) => (by_code[i.name] = i));

	rows.forEach((r) => {
		const item = by_code[r.item_code];
		if (!item) return;
		ITEM_FIELDS_TO_FILL.forEach((f) => {
			if (!r[f] && item[f]) r[f] = item[f];
		});
		if (!r.uom && r.stock_uom) r.uom = r.stock_uom;
		if (!flt(r.conversion_factor) && r.uom === r.stock_uom) r.conversion_factor = 1;
	});
	frm.refresh_field("items");
}
