"""
Live figures for the Analytics page (static/src/js/analytics.js), per programme so the page can filter by programme.
Digital cash (CASH_DIGITAL) only. Three sources:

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

Staff Portal API (g2p_pbms.staff_portal_api_url, signed like the beneficiary list screen)
  map        households due a payment per state, for every cycle in history. The Bridge gives each cycle's
             beneficiaries and whether they were paid; the cycle's disbursement list, read through the Staff Portal
             API's /search_beneficiaries (openg2p-bg-task-registry-adapters reads the NSR and returns each
             household's geo-coordinates), gives where they live; the state comes from the NSR's Natural Earth
             borders (nigeria_states.py). Only counts per state leave the server, never a location.

If the Bridge database is not configured or cannot be read, the PBMS figures are still returned and the page shows
the payment figures as unavailable. The same goes for the Staff Portal API and the map. It never falls back to
made-up numbers.
"""

import json
import logging
import time
from collections import OrderedDict
from contextlib import closing
from datetime import datetime

import requests
from openg2p_bg_task_models.schemas import (
    BeneficiarySearchRequest,
    BeneficiarySearchRequestBody,
    BeneficiarySearchRequestPayload,
)
from openg2p_fastapi_common.schemas import G2PPaginationRequest, G2PRequestHeader

from odoo import _, api, fields, models
from odoo.exceptions import AccessError

from odoo.addons.pbms_theme_nigeria.models.payment_status import _bridge_db_connect

from . import nigeria_states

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

# Map: each beneficiary of each non-cancelled digital cash cycle of the given programmes, and whether it was paid.
_MAP_BENEFICIARIES_SQL = """
    SELECT e.benefit_program_id::text,
           e.disbursement_cycle_id::text,
           d.beneficiary_id,
           BOOL_OR(r.disbursement_id IS NOT NULL AND NOT COALESCE(r.reversal_found, FALSE))
    FROM disbursement_envelopes e
    JOIN disbursements d ON d.disbursement_envelope_id = e.id
    LEFT JOIN disbursement_recons r ON r.disbursement_id = d.id
    WHERE UPPER(COALESCE(e.cancellation_status, '')) <> 'CANCELLED'
      AND e.benefit_type = %(benefit_type)s
      AND e.benefit_program_id::text = ANY(%(programs)s)
      AND d.beneficiary_id IS NOT NULL
    GROUP BY 1, 2, 3
"""


# Staff Portal API paging, and the per-process cache of {household id: state} per finished disbursement list
# (a finished list never changes, so each Odoo worker reads a list once).
PAGE_SIZE = 1000
API_TIMEOUT = 10        # seconds per Staff Portal call, as the other PBMS callers use
MAP_DEADLINE = 25       # seconds for all calls of one page load, well inside Odoo's request time limit
LIST_CACHE_SIZE = 50
_LIST_STATES = OrderedDict()
NO_LOCATION = None      # household not found, or no usable coordinates
OUTSIDE = ""            # coordinates nowhere near a state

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
        data["map"] = self._map_figures([p["id"] for p in programs]) if data["bridge"]["ok"] else {
            "ok": False, "message": _("Map unavailable: payment figures could not be read."), "cycles": {},
        }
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

    # ---------- Map: households due per state ----------
    @api.model
    def _map_figures(self, program_ids):
        """{"ok", "message", "cycles": {program id: {cycle id: {"states": {name: {"due", "paid"}},
        "notLocated", "outside"}}}}. Keyed like "history", so the page follows the programme and cycle filters."""
        result = {"ok": False, "message": "", "cycles": {}}
        if not program_ids:
            result["ok"] = True
            return result
        try:
            bridge = _bridge_db_connect()
            if bridge is None:
                raise RuntimeError(_("the G2P Bridge database is not configured"))
            with closing(bridge), bridge.cursor() as cr:
                cr.execute(_MAP_BENEFICIARIES_SQL, {
                    "benefit_type": BENEFIT_TYPE, "programs": [str(p) for p in program_ids],
                })
                rows = cr.fetchall()
            states_by_cycle = self._cycle_household_states(
                {row[1] for row in rows}, deadline=time.monotonic() + MAP_DEADLINE
            )
        except Exception as e:
            _logger.warning("PBMS Analytics: could not read the map figures: %s", e)
            result["message"] = _("Map unavailable: %s") % e
            return result

        cycles = result["cycles"]
        for prog_id, cycle_id, beneficiary_id, paid in rows:
            cell = cycles.setdefault(prog_id, {}).setdefault(cycle_id, {"states": {}, "notLocated": 0, "outside": 0})
            name = states_by_cycle.get(cycle_id, {}).get(beneficiary_id, NO_LOCATION)
            if name is NO_LOCATION:
                cell["notLocated"] += 1
            elif name == OUTSIDE:
                cell["outside"] += 1
            else:
                st = cell["states"].setdefault(name, {"due": 0, "paid": 0})
                st["due"] += 1
                st["paid"] += 1 if paid else 0
        result["ok"] = True
        return result

    @api.model
    def _cycle_household_states(self, cycle_ids, deadline=None):
        """{cycle id: {household id: state name | OUTSIDE | NO_LOCATION}} from the cycles' disbursement lists."""
        ids = [int(c) for c in cycle_ids if c and str(c).isdigit()]
        lists = self.env["g2p.beneficiary.list"].sudo().search([("disbursement_cycle_id", "in", ids)]) if ids else []
        result = {}
        for lst in lists:
            result.setdefault(str(lst.disbursement_cycle_id.id), {}).update(
                self._list_household_states(lst, deadline=deadline)
            )
        return result

    @api.model
    def _list_household_states(self, lst, deadline=None):
        key = lst.beneficiary_list_id
        if key in _LIST_STATES:
            _LIST_STATES.move_to_end(key)
            return _LIST_STATES[key]
        west, south, east, north = nigeria_states.NIGERIA_BBOX
        states = {}
        for household in self._search_list_households(lst, deadline=deadline):
            lat, lng = household.get("latitude"), household.get("longitude")
            if lat is None or lng is None:
                states[household["internal_record_id"]] = NO_LOCATION
                continue
            # Rounded to ~1.1 km before the lookup: the lookup is cached per grid cell.
            lat, lng = round(float(lat), 2), round(float(lng), 2)
            name = nigeria_states.state_name_at(lat, lng) if south <= lat <= north and west <= lng <= east else None
            states[household["internal_record_id"]] = name or OUTSIDE
        if lst.eligibility_process_status == "complete":
            _LIST_STATES[key] = states
            while len(_LIST_STATES) > LIST_CACHE_SIZE:
                _LIST_STATES.popitem(last=False)
        return states

    @api.model
    def _search_list_households(self, lst, deadline=None):
        """Every household of a beneficiary list, page by page, through the Staff Portal API's /search_beneficiaries.
        Raises once `deadline` (time.monotonic()) has passed, so a slow Staff Portal makes only the map unavailable."""
        params = self.env["ir.config_parameter"].sudo()
        api_url = params.get_param("g2p_pbms.staff_portal_api_url")
        if not api_url:
            raise RuntimeError(_("the Staff Portal API URL is not set (General Settings)"))
        sender_id = params.get_param("g2p_pbms.keymanager_sign_application_id") or ""
        target_registry = lst.program_id.target_registry or "household"
        households, page, pages = [], 1, 1
        while page <= pages:
            timeout = API_TIMEOUT
            if deadline is not None:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise RuntimeError(_("the Staff Portal API took too long; try Refresh in a moment"))
                timeout = min(API_TIMEOUT, left)
            payload = BeneficiarySearchRequest(
                request_header=G2PRequestHeader(
                    sender_app_mnemonic=sender_id,
                    sender_app_url="",
                    request_id="pbms-analytics",
                    request_timestamp=datetime.utcnow().isoformat(),
                ),
                request_body=BeneficiarySearchRequestBody(
                    pagination_request=G2PPaginationRequest(
                        current_page=page, page_size=PAGE_SIZE, sort_by="internal_record_id asc", search_text="",
                    ),
                    request_payload=BeneficiarySearchRequestPayload(
                        beneficiary_list_id=lst.beneficiary_list_id, target_registry=target_registry,
                    ),
                ),
            ).model_dump(mode="json")
            signature = self.env["keymanager.provider"].jwt_sign_keymanager(
                json.dumps(payload, indent=None, separators=(",", ":"), sort_keys=True)
            )
            headers = {"content-type": "application/json"}
            if signature:
                headers["Signature"] = signature
            response = requests.post(f"{api_url}/search_beneficiaries", json=payload, headers=headers, timeout=timeout)
            response.raise_for_status()
            body = response.json()
            header = body.get("response_header") or {}
            if str(header.get("response_status", "")).lower().endswith("error"):
                raise RuntimeError(_("the Staff Portal API refused the beneficiary search (%s)")
                                   % (header.get("response_error_code") or "no error code"))
            res = body.get("response_body") or {}
            batch = (res.get("response_payload") or {}).get("beneficiaries") or []
            if batch and "latitude" not in batch[0]:
                raise RuntimeError(_("the Staff Portal API does not return household coordinates yet "
                                     "(deploy the updated openg2p-bg-task-registry-adapters)"))
            households.extend(batch)
            pages = int((res.get("pagination_response") or {}).get("number_of_pages") or 0)
            page += 1
        return households
