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

var ITEM_FIELDS_TO_FILL = ["item_name", "description", "item_group", "brand", "gst_hsn_code", "stock_uom"];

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

/************************************
 * ITEMS TABLE LAYOUT (same as Sales Order)
 ************************************/
var QT_ITEMS_COLUMNS = [
	{ fieldname: "item_code", columns: 1 },
	{ fieldname: "description", columns: 2 },
	{ fieldname: "qty", columns: 1 },
	{ fieldname: "price_list_rate", columns: 1 }, // List Price
	{ fieldname: "discount_percentage", columns: 1 }, // Discount %
	{ fieldname: "rate", columns: 1 }, // Discount Price (rate after discount)
	{ fieldname: "amount", columns: 1 },
	{ fieldname: "additional_notes", columns: 2 }, // Remark
];

frappe.ui.form.on("Quotation", {
	refresh(frm) {
		qt_set_items_columns(frm);
		// Custom Download/Upload Template disabled - standard grid Download/Upload is used.
		// Blank Item Name / Description / HSN from a standard upload are filled on save
		// by fill_blank_item_details (validate).
		// qt_setup_items_template_buttons(frm);
	},
});

function qt_set_items_columns(frm) {
	const grid = frm.fields_dict?.items?.grid;
	if (!grid) return;
	const current = frappe.model.user_settings[frm.doctype]?.GridView?.[grid.doctype];
	if (JSON.stringify(current) === JSON.stringify(QT_ITEMS_COLUMNS)) return; // already applied
	const value = {};
	value[grid.doctype] = QT_ITEMS_COLUMNS;
	frappe.model.user_settings.save(frm.doctype, "GridView", value).then((r) => {
		frappe.model.user_settings[frm.doctype] = r.message || r;
		grid.reset_grid();
		frm.refresh_field("items");
	});
}

/************************************
 * ITEMS DOWNLOAD / UPLOAD TEMPLATE  (DISABLED - not required for Quotation)
 * Template has no Item Name / Description / HSN - they come from the Item master.
 ************************************/
/*
function qt_setup_items_template_buttons(frm) {
	const grid = frm.fields_dict?.items?.grid;
	if (!grid) return;
	const $wrapper = $(grid.wrapper);

	if (!$wrapper.hasClass("qt-items-grid-custom")) {
		$wrapper.addClass("qt-items-grid-custom");
		if (!$("#qt-items-grid-custom-style").length) {
			$(
				'<style id="qt-items-grid-custom-style">' +
					".qt-items-grid-custom .grid-download," +
					".qt-items-grid-custom .grid-upload { display:none !important; }" +
					"</style>"
			).appendTo("head");
		}
	}

	setTimeout(() => {
		if ($wrapper.find(".custom-qt-template-btns").length) return;
		const $footer = $wrapper.find(".grid-footer");
		const $custom = $('<div class="custom-qt-template-btns flex gap-2"></div>');

		$custom.append(
			$('<button class="btn btn-xs btn-secondary">')
				.text(__("Download Template"))
				.on("click", () => {
					const qt = !frm.is_new() && frm.doc.name ? encodeURIComponent(frm.doc.name) : "";
					window.open(
						frappe.urllib.get_full_url(
							"/api/method/export.api.quotation_items_template.get_quotation_items_template" +
								(qt ? `?quotation=${qt}` : "")
						),
						"_blank"
					);
				})
		);
		$custom.append(
			$('<button class="btn btn-xs btn-secondary">')
				.text(__("Upload Template"))
				.on("click", () => qt_show_items_upload_dialog(frm))
		);

		const $downloadBtn = $wrapper.find(".grid-download");
		if ($downloadBtn.length && !$downloadBtn.parent().is($footer)) {
			$downloadBtn.parent().append($custom);
		} else {
			$custom.css("margin-left", "auto");
			($footer.length ? $footer : $wrapper).append($custom);
		}
	}, 400);
}

function qt_show_items_upload_dialog(frm) {
	const d = new frappe.ui.Dialog({
		title: __("Upload Items Template"),
		fields: [
			{
				label: __("File (.xlsx or .csv)"),
				fieldname: "template_file",
				fieldtype: "Attach",
				reqd: 1,
				description: __(
					"Use the Download Template file. Only Item Code is required; " +
						"Item Name, Description and HSN are taken from the Item master. " +
						"Uploaded rows replace the current items."
				),
			},
		],
		primary_action_label: __("Import"),
		primary_action(values) {
			const ext = (values.template_file || "").split(".").pop().toLowerCase();
			if (!["xlsx", "csv"].includes(ext)) {
				frappe.msgprint(__("Only .xlsx and .csv files are supported."));
				return;
			}
			d.get_primary_btn().prop("disabled", true).text(__("Importing…"));
			frappe.call({
				method: "export.api.quotation_items_template.parse_quotation_items",
				args: { file_url: values.template_file },
				callback(r) {
					const rows = r.message || [];
					frm.clear_table("items");
					rows.forEach((row) => Object.assign(frm.add_child("items"), row));
					frm.refresh_field("items");
					frm.cscript.calculate_taxes_and_totals && frm.cscript.calculate_taxes_and_totals();
					frm.dirty();
					d.hide();
					frappe.show_alert(
						{ message: __("{0} item row(s) imported. Please review and Save.", [rows.length]), indicator: "green" },
						6
					);
				},
				error() {
					d.get_primary_btn().prop("disabled", false).text(__("Import"));
				},
			});
		},
	});
	d.show();
}
*/
