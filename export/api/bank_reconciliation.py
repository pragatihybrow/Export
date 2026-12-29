import frappe
from frappe.utils import flt

import erpnext
from erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool import (
	get_linked_payments as _core_get_linked_payments,
)
from erpnext.accounts.doctype.bank_transaction.bank_transaction import (
	get_related_bank_gl_entries,
	get_total_allocated_amount,
)
from erpnext.accounts.utils import get_account_currency


@frappe.whitelist()
def get_linked_payments_with_deductions(
	bank_transaction_name,
	document_types=None,
	from_date=None,
	to_date=None,
	filter_by_reference_date=None,
	from_reference_date=None,
	to_reference_date=None,
):
	"""
	Override for erpnext.accounts.doctype.bank_reconciliation_tool
	.bank_reconciliation_tool.get_linked_payments.

	Core computes the "Remaining" amount shown for a Payment Entry candidate from
	base_paid_amount_after_tax, which has two problems:

	1. It only ever accounts for the "Advance Taxes and Charges" table (see
	   PaymentEntry.set_amounts_after_tax). It never subtracts the "Deductions or
	   Loss" table, so any Payment Entry with GST / bank-charge amounts entered
	   there shows an overstated "Remaining" that never matches the bank
	   statement amount.

	2. It is always in company currency (INR). For a foreign-currency bank
	   account (e.g. HDFC EEFC in USD) the tool shows the INR value with the
	   account's currency symbol ("$ 37,660.85" instead of "$ 421.00").
	   Reconciliation itself allocates from the bank GL entry in account
	   currency (bank_transaction.get_related_bank_gl_entries), so only the
	   displayed / matched amount is wrong.

	This calls the core function unchanged (so ranking, filters and every other
	document type keep working exactly as before) and only adjusts Payment Entry
	rows afterwards:

	- company-currency bank account: subtract each entry's full deductions
	  total from "Remaining" (unchanged behaviour). Every deduction row
	  (including ones flagged is_exchange_gain_loss) reduces the actual net
	  amount posted to the bank account, so all of them are subtracted here -
	  unlike PaymentEntry.allocate_amount_to_references, which excludes
	  exchange-gain-loss rows for a different purpose.
	- foreign-currency bank account: rebuild "Remaining" in the account's
	  currency from the bank GL entry, minus amounts already reconciled against
	  other bank transactions, minus deductions converted at the entry's
	  bank-side exchange rate.
	"""
	vouchers = _core_get_linked_payments(
		bank_transaction_name,
		document_types,
		from_date,
		to_date,
		filter_by_reference_date,
		from_reference_date,
		to_reference_date,
	)

	pe_names = list({v["name"] for v in vouchers if v.get("doctype") == "Payment Entry"})
	if not pe_names:
		return vouchers

	deduction_totals = {}
	for row in frappe.get_all(
		"Payment Entry Deduction",
		filters={"parent": ["in", pe_names]},
		fields=["parent", "amount"],
	):
		deduction_totals[row.parent] = deduction_totals.get(row.parent, 0) + flt(row.amount)

	bank_account = frappe.db.get_value("Bank Transaction", bank_transaction_name, "bank_account")
	gl_account, company = frappe.db.get_value("Bank Account", bank_account, ["account", "company"])

	if get_account_currency(gl_account) != erpnext.get_company_currency(company):
		_set_remaining_in_account_currency(vouchers, pe_names, gl_account, deduction_totals)
		return vouchers

	for voucher in vouchers:
		if voucher.get("doctype") != "Payment Entry":
			continue
		total_deduction = deduction_totals.get(voucher["name"])
		if total_deduction:
			voucher["paid_amount"] = flt(voucher["paid_amount"]) - total_deduction

	return vouchers


def _set_remaining_in_account_currency(vouchers, pe_names, gl_account, deduction_totals):
	docs = [("Payment Entry", name) for name in pe_names]
	gl_amounts = get_related_bank_gl_entries(docs)
	allocations = get_total_allocated_amount(docs)

	rates = {
		pe.name: pe
		for pe in frappe.get_all(
			"Payment Entry",
			filters={"name": ["in", pe_names]},
			fields=["name", "paid_to", "source_exchange_rate", "target_exchange_rate"],
		)
	}

	for voucher in vouchers:
		if voucher.get("doctype") != "Payment Entry":
			continue

		key = ("Payment Entry", voucher["name"])
		amount = flt((gl_amounts.get(key) or {}).get(gl_account))
		allocated = flt(((allocations.get(key) or {}).get(gl_account) or {}).get("total"))

		deduction = 0.0
		if total_deduction := deduction_totals.get(voucher["name"]):
			pe = rates[voucher["name"]]
			rate = pe.target_exchange_rate if pe.paid_to == gl_account else pe.source_exchange_rate
			deduction = total_deduction / flt(rate or 1)

		voucher["paid_amount"] = flt(amount - allocated - deduction, 2)
