"""
Live figures for the Analytics page (static/src/js/analytics.js), per programme so the page can filter by programme.
Digital cash (CASH_DIGITAL) only. Two sources:

PBMS (this Odoo database)
  programs   g2p.program.definition; enrolled = beneficiaries on the programme's latest approved enrolment cycle;
             status from the latest disbursement cycle (failed envelope creation, list awaiting approval).

G2P Bridge database (read-only session, same connection as View Payments: NSIPA_BRIDGE_DB_* on pbms-odoo)
  history    every non-cancelled CASH_DIGITAL cycle per programme, newest first (for the page's cycle filter);
  cycles     current cycle per programme = the first of its history.
             Each payment (disbursements row) is counted once as:
               paid          bank statement debit, not reversed            (disbursement_recons)
               returned      reversed by the bank                          (disbursement_recons.reversal_found)
               no account    no bank result, no bank account resolved, and the batch is past address resolution
               awaiting      anything else (still being processed or waiting for the bank statement)
  monthly    payments credited per month this year (statement debits not reversed), per programme and in total:
             households paid (distinct beneficiaries) and Naira.

If the Bridge database is not configured or cannot be read, the PBMS figures are still returned and the page shows
the payment figures as unavailable. It never falls back to made-up numbers.
"""

import logging
from contextlib import closing

from odoo import _, api, fields, models
from odoo.exceptions import AccessError

from odoo.addons.pbms_theme_nigeria.models.payment_status import _bridge_db_connect

_logger = logging.getLogger(__name__)

ACCESS_GROUP = "pbms_rbac_nigeria.group_system_administration"
BENEFIT_TYPE = "CASH_DIGITAL"

# Every non-cancelled digital cash cycle per programme, newest first (by when the Bridge received it).
# The first row of each programme is its current cycle.
_CYCLES_SQL = """
    SELECT e.benefit_program_id,
           e.disbursement_cycle_id::text,
           MAX(e.cycle_code_mnemonic),
           MAX(e.disbursement_schedule_date),
           COUNT(d.id),
           COUNT(*) FILTER (WHERE r.disbursement_id IS NOT NULL AND NOT COALESCE(r.reversal_found, FALSE)),
           COUNT(*) FILTER (WHERE COALESCE(r.reversal_found, FALSE)),
           COUNT(*) FILTER (WHERE r.disbursement_id IS NULL
                              AND COALESCE(fa.bank_account_number, '') = ''
                              AND (b.fa_resolution_status = 'PROCESSED' OR b.sponsor_bank_dispatch_status = 'PROCESSED'))
    FROM disbursement_envelopes e
    JOIN disbursements d ON d.disbursement_envelope_id = e.id
    LEFT JOIN disbursement_batch_control b ON b.id = d.disbursement_batch_control_id
    LEFT JOIN disbursement_resolution_financial_address fa ON fa.disbursement_id = d.id
    LEFT JOIN disbursement_recons r ON r.disbursement_id = d.id
    WHERE UPPER(COALESCE(e.cancellation_status, '')) <> 'CANCELLED'
      AND e.benefit_type = %(benefit_type)s
    GROUP BY e.benefit_program_id, e.disbursement_cycle_id
    ORDER BY e.benefit_program_id, MAX(e.receipt_time_stamp) DESC NULLS LAST
"""

_MONTHLY_SQL = """
    SELECT month, program_id, COUNT(DISTINCT beneficiary_id), COALESCE(SUM(quantity), 0)
    FROM (
        SELECT to_char(date_trunc('month', r.remittance_entry_date), 'YYYY-MM') AS month,
               e.benefit_program_id AS program_id,
               d.beneficiary_id,
               d.disbursement_quantity AS quantity
        FROM disbursement_recons r
        JOIN disbursements d ON d.id = r.disbursement_id
        JOIN disbursement_envelopes e ON e.id = d.disbursement_envelope_id
        WHERE NOT COALESCE(r.reversal_found, FALSE)
          AND r.remittance_entry_date >= date_trunc('year', CURRENT_DATE)
          AND e.benefit_type = %(benefit_type)s
    ) x
    GROUP BY GROUPING SETS ((month, program_id), (month))
    ORDER BY month
"""

# Programme status shown in the Programmes table: (key, label). The key picks the colour on the page.
STATUS_FAILED = ("bad", "Sending to bank failed")
STATUS_APPROVAL = ("warn", "Awaiting approval")
STATUS_NONE = ("none", "No payments yet")
STATUS_PAYING = ("warn", "Payment in progress")
STATUS_PAID = ("ok", "Paid")


class PbmsAnalytics(models.AbstractModel):
    _name = "pbms.analytics"
    _description = "PBMS Analytics dashboard data"

    @api.model
    def get_dashboard_data(self):
        if not self.env.user.has_group(ACCESS_GROUP):
            raise AccessError(_("Analytics is available to System Administration only."))
        programs = self._pbms_programs()
        data = {"programs": programs, "generatedAt": fields.Datetime.to_string(fields.Datetime.now())}
        data.update(self._bridge_figures())
        self._set_status(programs, data["cycles"] if data["bridge"]["ok"] else None)
        return data

    # ---------- PBMS ----------
    @api.model
    def _pbms_programs(self):
        programs = self.env["g2p.program.definition"].sudo().search(
            [("program_status", "=", "ACTIVE")], order="program_mnemonic"
        )
        if not programs:
            return []

        # Latest approved enrolment cycle per programme (newest first, keep the first seen).
        enrolled = {}
        for cycle in self.env["g2p.enrollment.cycle"].sudo().search(
            [("program_id", "in", programs.ids), ("cycle_approved", "=", True)],
            order="program_id, cycle_number desc, id desc",
        ):
            enrolled.setdefault(cycle.program_id.id, cycle.current_beneficiary_count or 0)

        # Latest disbursement cycle per programme.
        latest_dc = {}
        for cycle in self.env["g2p.disbursement.cycle"].sudo().search(
            [("program_id", "in", programs.ids)], order="program_id, cycle_number desc, id desc"
        ):
            latest_dc.setdefault(cycle.program_id.id, cycle)

        lists = self.env["g2p.beneficiary.list"].sudo()
        result = []
        for prog in programs:
            dc = latest_dc.get(prog.id)
            dc_lists = lists.search([("disbursement_cycle_id", "=", dc.id)]) if dc else lists
            result.append(
                {
                    "id": prog.id,
                    "mnemonic": prog.program_mnemonic,
                    "name": prog.program_mnemonic,  # the programme name (not the description)
                    "enrolled": enrolled.get(prog.id, 0),
                    "latestCycleId": dc.id if dc else False,
                    "latestCycleName": dc.cycle_name if dc else "",
                    "envelopeFailed": any(lst.envelope_creation_status == "failed" for lst in dc_lists),
                    "awaitingApproval": any(lst.workflow_approval_status == "PENDING" for lst in dc_lists),
                }
            )
        return result

    @api.model
    def _set_status(self, programs, cycles):
        """Status of each programme's latest cycle. cycles is None when the Bridge could not be read."""
        for prog in programs:
            cur = (cycles or {}).get(str(prog["id"]))
            sent = bool(cur) and str(cur["cycleId"]) == str(prog["latestCycleId"])
            if prog["awaitingApproval"]:
                key, label = STATUS_APPROVAL
            elif prog["envelopeFailed"] and not sent:
                key, label = STATUS_FAILED
            elif cycles is None:
                key, label = ("none", "")
            elif not cur:
                key, label = STATUS_NONE
            elif cur["awaiting"]:
                key, label = STATUS_PAYING
            else:
                key, label = STATUS_PAID
            prog["statusKey"], prog["statusLabel"] = key, label

    # ---------- G2P Bridge ----------
    @api.model
    def _bridge_figures(self):
        empty = {"bridge": {"ok": False, "message": ""}, "cycles": {}, "history": {}, "monthly": {"all": []}}
        try:
            conn = _bridge_db_connect()
        except Exception as e:
            _logger.warning("PBMS Analytics: could not connect to the G2P Bridge DB: %s", e)
            empty["bridge"]["message"] = _("Payment figures unavailable: the G2P Bridge database could not be reached.")
            return empty
        if conn is None:
            empty["bridge"]["message"] = _(
                "Payment figures unavailable: the G2P Bridge database is not configured (NSIPA_BRIDGE_DB_* on pbms-odoo)."
            )
            return empty
        params = {"benefit_type": BENEFIT_TYPE}
        try:
            with closing(conn), conn.cursor() as cr:
                cr.execute(_CYCLES_SQL, params)
                cycle_rows = cr.fetchall()
                cr.execute(_MONTHLY_SQL, params)
                month_rows = cr.fetchall()
        except Exception as e:
            _logger.warning("PBMS Analytics: could not read figures from the G2P Bridge DB: %s", e)
            empty["bridge"]["message"] = _("Payment figures unavailable: %s") % e
            return empty

        # Envelope disbursement_cycle_id is the PBMS disbursement cycle id: show its PBMS name where it exists.
        ids = {int(row[1]) for row in cycle_rows if row[1] and str(row[1]).isdigit()}
        pbms_names = {
            str(c.id): c.cycle_name
            for c in self.env["g2p.disbursement.cycle"].sudo().browse(list(ids)).exists()
            if c.cycle_name
        }
        history = {}
        for prog_id, cycle_id, cycle_name, schedule, due, paid, returned, no_account in cycle_rows:
            due, paid, returned, no_account = (int(v or 0) for v in (due, paid, returned, no_account))
            history.setdefault(str(prog_id), []).append({
                "cycleId": cycle_id,
                "cycleName": pbms_names.get(str(cycle_id)) or cycle_name or "",
                "scheduleDate": fields.Date.to_string(schedule) if schedule else False,
                "due": due,
                "paid": paid,
                "returned": returned,
                "noAccount": no_account,
                "awaiting": max(0, due - paid - returned - no_account),
            })
        cycles = {prog: rows[0] for prog, rows in history.items()}

        monthly = {"all": []}
        for month, prog_id, households, amount in month_rows:
            key = "all" if prog_id is None else str(prog_id)
            monthly.setdefault(key, []).append({"month": month, "paid": int(households or 0), "amount": float(amount or 0)})

        return {"bridge": {"ok": True, "message": ""}, "cycles": cycles, "history": history, "monthly": monthly}
