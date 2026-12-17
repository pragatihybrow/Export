// GME-Pending Sales Order Analysis with Fixed Column: Sales Order lines that still have Qty to Deliver.
// Separate report; "Sales Order Item Close Analysis" is not changed.

frappe.query_reports["GME-Pending Sales Order Analysis with Fixed Column"] = {
    filters: [
        {
            fieldname: "company",
            label: __("Company"),
            fieldtype: "Link",
            options: "Company",
            reqd: 1,
            default: frappe.defaults.get_default("company"),
        },
        {
            fieldname: "from_date",
            label: __("From Date"),
            fieldtype: "Date",
            reqd: 1,
            default: frappe.datetime.year_start(),
        },
        {
            fieldname: "to_date",
            label: __("To Date"),
            fieldtype: "Date",
            reqd: 1,
            default: frappe.datetime.get_today(),
        },
        {
            fieldname: "sales_order",
            label: __("Sales Order"),
            fieldtype: "MultiSelectList",
            options: "Sales Order",
            get_data: function (txt) {
                let filters = { docstatus: 1 };
                const from_date = frappe.query_report.get_filter_value("from_date");
                const to_date = frappe.query_report.get_filter_value("to_date");
                if (from_date && to_date) filters["transaction_date"] = ["between", [from_date, to_date]];
                return frappe.db.get_link_options("Sales Order", txt, filters);
            },
        },
        {
            fieldname: "customer",
            label: __("Customer"),
            fieldtype: "Link",
            options: "Customer",
        },
        {
            fieldname: "warehouse",
            label: __("Warehouse"),
            fieldtype: "Link",
            options: "Warehouse",
        },
        {
            fieldname: "status",
            label: __("Status"),
            fieldtype: "MultiSelectList",
            get_data: function () {
                return ["To Pay", "To Bill", "To Deliver", "To Deliver and Bill", "Completed", "Closed"].map(
                    (s) => ({ value: s, label: __(s), description: "" })
                );
            },
        },
        {
            fieldname: "item_status",
            label: __("Item Status"),
            fieldtype: "MultiSelectList",
            get_data: function () {
                return ["Open", "Closed"].map((s) => ({ value: s, label: __(s), description: "" }));
            },
        },
    ],

    formatter: function (value, row, column, data, default_formatter) {
        value = default_formatter(value, row, column, data);

        if (column.fieldname == "delivered_qty" && data && data.delivered_qty > 0) {
            value = "<span style='color:green;'>" + value + "</span>";
        }
        if (column.fieldname == "delay" && data && data.delay > 0) {
            value = "<span style='color:red;'>" + value + "</span>";
        }
        if (column.fieldname == "item_status" && data && data.item_status) {
            const colors = { Open: "orange", Closed: "red" };
            value = `<span class="indicator-pill ${colors[data.item_status] || "gray"}">${value}</span>`;
        }
        return value;
    },
};
