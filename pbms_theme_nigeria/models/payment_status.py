"""
Payment status per beneficiary for a disbursement envelope (Disbursement Cycle > Disbursement Envelopes > View Payments).

The G2P Bridge keeps the per-beneficiary outcome in its own database:
  disbursements                              one row per beneficiary (id = the disbursement id PBMS sent)
  disbursement_resolution_financial_address  the bank account the mapper (NSR) resolved; none = never sent
  disbursement_recons                        what the bank statement (MT940) said: paid, or reversed + reason
  envelope_batch_status_for_cash             envelope totals (shipped / reconciled / reversed)

PBMS reads them directly, read-only. Connection from environment variables on the pbms-odoo deployment (kept out of
System Parameters so the password is not visible in the UI):
  NSIPA_BRIDGE_DB_HOST      default commons-postgresql
  NSIPA_BRIDGE_DB_PORT      default 5432
  NSIPA_BRIDGE_DB_NAME      default openg2p_g2p_bridge_db
  NSIPA_BRIDGE_DB_USER      required (a read-only role)
  NSIPA_BRIDGE_DB_PASSWORD  required

The "View Payments" button shows only when the envelope is done: funds blocked at the bank, payments shipped, and
every shipped payment reconciled from the bank statement. At that point a beneficiary with no bank result was never
sent (no bank account), not "pending". If the connection is not configured or fails, the button stays hidden.
"""

import logging
import os
from contextlib import closing

import psycopg2

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

PAYMENT_STATUSES = [
    ("paid", "Paid"),
    ("reversed", "Reversed / Failed"),
    ("not_sent", "Not Sent - No Bank Account"),
    ("pending", "Sent - Awaiting Bank Statement"),
    ("cancelled", "Cancelled"),
]

# Bank reversal codes (MT940 statement) shown as plain words; unknown codes become "Some code" from SOME_CODE.
REVERSAL_REASONS = {
    "ACCOUNT_NOT_FOUND": "Account not found",
    "ACCOUNT_CLOSED": "Account closed",
    "ACCOUNT_DORMANT": "Account dormant",
    "ACCOUNT_BLOCKED": "Account blocked",
    "ACCOUNT_FROZEN": "Account frozen",
    "ACCOUNT_DECEASED": "Account holder deceased",
    "BENEFICIARY_DECEASED": "Beneficiary deceased",
    "INVALID_ACCOUNT": "Invalid account number",
    "INVALID_ACCOUNT_NUMBER": "Invalid account number",
    "NAME_MISMATCH": "Account name does not match",
    "INSUFFICIENT_FUNDS": "Insufficient funds",
    "LIMIT_EXCEEDED": "Account limit exceeded",
}


def _readable_reason(code):
    if not code:
        return code
    code = code.strip()
    if code.upper() in REVERSAL_REASONS:
        return REVERSAL_REASONS[code.upper()]
    if code.isupper() or "_" in code:
        return code.replace("_", " ").strip().capitalize()
    return code


_READY_SQL = """
    SELECT disbursement_envelope_id
    FROM envelope_batch_status_for_cash
    WHERE disbursement_envelope_id = ANY(%s)
      AND funds_blocked_with_bank = 'FUNDS_BLOCK_SUCCESS'
      AND COALESCE(number_of_disbursements_shipped, 0) > 0
      AND COALESCE(number_of_disbursements_reconciled, 0) >= COALESCE(number_of_disbursements_shipped, 0)
"""

_PAYMENTS_SQL = """
    SELECT d.id,
           d.beneficiary_id,
           COALESCE(NULLIF(d.beneficiary_name, ''), fa.mapper_resolved_name, r.beneficiary_name_from_bank),
           d.disbursement_quantity,
           fa.bank_account_number,
           fa.bank_code,
           CASE WHEN d.cancellation_status = 'CANCELLED'     THEN 'cancelled'
                WHEN r.disbursement_id IS NOT NULL AND r.reversal_found THEN 'reversed'
                WHEN r.disbursement_id IS NOT NULL           THEN 'paid'
                WHEN COALESCE(fa.bank_account_number, '') = '' THEN 'not_sent'
                ELSE 'pending' END,
           r.reversal_reason,
           r.remittance_reference_number,
           COALESCE(r.reversal_entry_date, r.remittance_entry_date)
    FROM disbursements d
    LEFT JOIN disbursement_resolution_financial_address fa ON fa.disbursement_id = d.id
    LEFT JOIN disbursement_recons r ON r.disbursement_id = d.id
    WHERE d.disbursement_envelope_id = %s
    ORDER BY d.beneficiary_id
"""


def _bridge_db_connect():
    """Read-only connection to the G2P Bridge DB, or None when not configured."""
    user = os.environ.get("NSIPA_BRIDGE_DB_USER")
    password = os.environ.get("NSIPA_BRIDGE_DB_PASSWORD")
    if not user or not password:
        return None
    return psycopg2.connect(
        host=os.environ.get("NSIPA_BRIDGE_DB_HOST", "commons-postgresql"),
        port=int(os.environ.get("NSIPA_BRIDGE_DB_PORT", "5432")),
        dbname=os.environ.get("NSIPA_BRIDGE_DB_NAME", "openg2p_g2p_bridge_db"),
        user=user,
        password=password,
        connect_timeout=3,
        options="-c default_transaction_read_only=on -c statement_timeout=30000",
    )


class NsipaDisbursementEnvelopeLine(models.TransientModel):
    _inherit = "g2p.api.disbursement.envelope.line"

    nsipa_payments_ready = fields.Boolean(compute="_compute_nsipa_payments_ready")

    def _compute_nsipa_payments_ready(self):
        self.nsipa_payments_ready = False
        envelope_ids = [eid for eid in self.mapped("disbursement_envelope_id") if eid]
        if not envelope_ids:
            return
        try:
            conn = _bridge_db_connect()
            if conn is None:
                _logger.info("NSIPA: View Payments hidden, NSIPA_BRIDGE_DB_USER/PASSWORD not set on pbms-odoo")
                return
            with closing(conn), conn.cursor() as cr:
                cr.execute(_READY_SQL, (envelope_ids,))
                ready = {row[0] for row in cr.fetchall()}
        except Exception as e:  # never break the cycle screen because the Bridge DB is unreachable
            _logger.warning("NSIPA: could not read envelope status from the Bridge DB: %s", e)
            return
        for line in self:
            line.nsipa_payments_ready = line.disbursement_envelope_id in ready

    def action_nsipa_view_payments(self):
        self.ensure_one()
        try:
            conn = _bridge_db_connect()
            if conn is None:
                raise UserError(_("Payment details are not configured (NSIPA_BRIDGE_DB_* on pbms-odoo)."))
            with closing(conn), conn.cursor() as cr:
                cr.execute(_PAYMENTS_SQL, (self.disbursement_envelope_id,))
                rows = cr.fetchall()
        except UserError:
            raise
        except Exception as e:
            _logger.error("NSIPA: could not read payments from the Bridge DB: %s", e)
            raise UserError(_("Could not read payment details from the G2P Bridge: %s") % e) from e

        households = self._nsipa_household_info()
        label = " · ".join(
            x for x in (self.benefit_program_mnemonic, self.cycle_code_mnemonic, self.benefit_code_mnemonic) if x
        )
        Payment = self.env["nsipa.envelope.payment"]
        Payment.search([("create_uid", "=", self.env.uid), ("disbursement_envelope_id", "=", self.disbursement_envelope_id)]).unlink()
        vals_list = []
        for r in rows:
            hh = households.get(r[1]) or {}
            vals_list.append(
                {
                    "disbursement_envelope_id": self.disbursement_envelope_id,
                    "envelope_label": label,
                    "disbursement_id": r[0],
                    "beneficiary_id": r[1],
                    "household_number": hh.get("functional_record_id") or r[1],
                    "beneficiary_name": hh.get("household_head_name") or r[2],
                    "community": hh.get("community"),
                    "amount": r[3] or 0.0,
                    "measurement_unit": self.measurement_unit,
                    "bank_account_number": r[4],
                    "bank_code": r[5],
                    "status": r[6],
                    "status_label": dict(PAYMENT_STATUSES).get(r[6], r[6]),
                    "reversal_reason": _readable_reason(r[7]),
                    "bank_reference": r[8],
                    "bank_entry_date": r[9],
                }
            )
        Payment.create(vals_list)
        return {
            "type": "ir.actions.client",
            "tag": "nsipa_envelope_payments",
            "name": _("Payments"),
            "params": {
                "envelope_id": self.disbursement_envelope_id,
                "subtitle": label,
                "unit": self.measurement_unit or "",
            },
        }

    def _nsipa_household_info(self):
        """NSR household details (functional id, head name, community) by internal_record_id, from the same
        staff-portal search the Beneficiaries tab uses. Empty dict if unavailable (the list then shows raw ids)."""
        info = {}
        wizard = self.wizard_id.sudo()
        if not wizard or not wizard.beneficiary_list_uuid:
            return info
        page, size = 1, 500
        try:
            while page <= 400:
                res = wizard.get_beneficiaries(wizard.id, page, size, "[]") or {}
                body = res.get("response_body") or {}
                payload = body.get("response_payload") or {}
                records = payload.get("beneficiaries") or (res.get("message") or {}).get("beneficiaries") or []
                for rec in records:
                    if rec.get("internal_record_id"):
                        info[rec["internal_record_id"]] = rec
                total = (
                    (body.get("pagination_response") or {}).get("number_of_items")
                    or payload.get("total_beneficiary_count")
                    or payload.get("beneficiary_count")
                    or 0
                )
                if not records or len(info) >= total:
                    break
                page += 1
        except Exception as e:
            _logger.warning("NSIPA: could not load household details for payments: %s", e)
        return info


class NsipaEnvelopePayment(models.TransientModel):
    _name = "nsipa.envelope.payment"
    _description = "Payment status per beneficiary (from the G2P Bridge)"
    _order = "household_number, beneficiary_id"
    _transient_max_hours = 2

    disbursement_envelope_id = fields.Char("Envelope ID", readonly=True, index=True)
    envelope_label = fields.Char("Program / Cycle / Benefit", readonly=True)
    disbursement_id = fields.Char("Disbursement ID", readonly=True)
    beneficiary_id = fields.Char("Registry Record ID", readonly=True)
    household_number = fields.Char("Household ID", readonly=True)
    beneficiary_name = fields.Char("Household Head", readonly=True)
    community = fields.Char("Community", readonly=True)
    amount = fields.Float("Amount", readonly=True)
    measurement_unit = fields.Char("Unit", readonly=True)
    bank_account_number = fields.Char("Account Number", readonly=True)
    bank_code = fields.Char("Bank", readonly=True)
    status = fields.Selection(PAYMENT_STATUSES, readonly=True)
    status_label = fields.Char("Status Label", readonly=True)
    reversal_reason = fields.Char("Failure Reason", readonly=True)
    bank_reference = fields.Char("Bank Reference", readonly=True)
    bank_entry_date = fields.Datetime("Bank Date", readonly=True)

    # ---------- used by the Payments screen (static/src/js/payment_status_action.js) ----------
    @api.model
    def _nsipa_domain(self, envelope_id, status=False, search=False):
        domain = [("create_uid", "=", self.env.uid), ("disbursement_envelope_id", "=", envelope_id)]
        if status:
            domain.append(("status", "=", status))
        if search:
            domain += ["|", "|", "|", ("household_number", "ilike", search), ("beneficiary_name", "ilike", search),
                       ("bank_account_number", "ilike", search), ("community", "ilike", search)]
        return domain

    @api.model
    def nsipa_summary(self, envelope_id):
        """Count and total amount per status, for the filter chips."""
        groups = self.read_group(self._nsipa_domain(envelope_id), ["amount:sum"], ["status"], lazy=False)
        labels = dict(PAYMENT_STATUSES)
        return [
            {"status": g["status"], "label": labels.get(g["status"], g["status"]), "count": g["__count"], "amount": g["amount"]}
            for g in groups
        ]

    @api.model
    def nsipa_page(self, envelope_id, status=False, search=False, offset=0, limit=15):
        domain = self._nsipa_domain(envelope_id, status, search)
        fields_ = ["household_number", "beneficiary_name", "community", "amount", "measurement_unit", "bank_code",
                   "bank_account_number", "status", "reversal_reason", "bank_reference"]
        return {"total": self.search_count(domain), "records": self.search_read(domain, fields_, offset=offset, limit=limit)}

    @api.model
    def nsipa_print(self, envelope_id, status=False, search=False):
        records = self.search(self._nsipa_domain(envelope_id, status, search))
        if not records:
            raise UserError(_("Nothing to print for this filter."))
        return self.env.ref("pbms_theme_nigeria.action_report_nsipa_envelope_payments").report_action(records)
