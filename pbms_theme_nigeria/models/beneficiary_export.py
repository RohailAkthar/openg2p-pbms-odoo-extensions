import base64
import logging
import os
import re
import tempfile
import time
from datetime import timedelta

import xlsxwriter

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

# (header, key in the staff-portal API beneficiary row) for household lists
HOUSEHOLD_COLUMNS = [
    ("Household ID", "functional_record_id"),
    ("Household Head", "household_head_name"),
    ("Community", "community"),
    ("Address", "hhaddress"),
    ("Survey Sponsor", "survey_sponsor"),
    ("Enumerator", "enumerator"),
]
OTHER_COLUMNS = [("Registry ID", "internal_record_id"), ("Name", "name")]

PAGE_SIZE = 2000  # beneficiaries per staff-portal API call
PAGE_ATTEMPTS = 3  # tries per page before the export fails
MAX_PAGES = 5000  # safety stop (10,000,000 beneficiaries)
STALE_RUNNING = timedelta(hours=3)  # a "running" export older than this is restarted

EXPORT_STATES = [
    ("none", "Not prepared"),
    ("queued", "Queued"),
    ("running", "Preparing"),
    ("done", "Ready"),
    ("failed", "Failed"),
]


def _parse_beneficiary_page(result):
    """Same response shapes the Beneficiaries tab understands -> (rows, total)."""
    if not result:
        return [], 0
    if result.get("message"):
        msg = result["message"]
        return msg.get("beneficiaries") or [], msg.get("total_beneficiary_count") or 0
    body = result.get("response_body") or {}
    payload = body.get("response_payload")
    if payload is not None:
        pagination = body.get("pagination_response") or {}
        total = pagination.get("number_of_items")
        if total is None:
            total = payload.get("total_beneficiary_count", payload.get("beneficiary_count", 0))
        return payload.get("beneficiaries") or [], total or 0
    return result.get("records") or [], result.get("total_count") or 0


class NsipaBeneficiaryListExport(models.Model):
    """Excel download of an approved disbursement list, built in the background (cron) page by page so a list of
    any size can be exported without hitting the web request time limit or loading everything in memory. An
    approved list no longer changes, so the file is built once and reused."""

    _inherit = "g2p.beneficiary.list"

    nsipa_export_state = fields.Selection(EXPORT_STATES, default="none", copy=False)
    nsipa_export_attachment_id = fields.Many2one("ir.attachment", copy=False, ondelete="set null")
    nsipa_export_progress = fields.Char(copy=False)
    nsipa_export_error = fields.Text(copy=False)
    nsipa_export_started_at = fields.Datetime(copy=False)

    def _nsipa_export_allowed(self):
        self.ensure_one()
        return self.list_stage == "disbursement" and self.workflow_approval_status == "APPROVED"

    def _nsipa_queue_export(self):
        to_queue = self.filtered(lambda l: l._nsipa_export_allowed() and l.nsipa_export_state in ("none", "failed"))
        if to_queue:
            to_queue.sudo().write({
                "nsipa_export_state": "queued",
                "nsipa_export_progress": False,
                "nsipa_export_error": False,
            })
            cron = self.env.ref("pbms_theme_nigeria.ir_cron_nsipa_beneficiary_export", raise_if_not_found=False)
            if cron:
                cron.sudo()._trigger()
        return to_queue

    # Prepare the file as soon as the last approval stage is passed.
    def action_approve_stage(self, reason=None):
        res = super().action_approve_stage(reason=reason)
        self._nsipa_queue_export()
        return res

    # ------------------------------------------------------------------ cron
    @api.model
    def _nsipa_cron_build_exports(self, limit=2):
        stale = self.sudo().search([
            ("nsipa_export_state", "=", "running"),
            ("nsipa_export_started_at", "<", fields.Datetime.now() - STALE_RUNNING),
        ])
        if stale:
            stale.write({"nsipa_export_state": "queued"})
        for lst in self.sudo().search([("nsipa_export_state", "=", "queued")], order="id", limit=limit):
            lst._nsipa_build_export()

    def _nsipa_build_export(self):
        self.ensure_one()
        self.write({
            "nsipa_export_state": "running",
            "nsipa_export_started_at": fields.Datetime.now(),
            "nsipa_export_progress": _("Starting"),
            "nsipa_export_error": False,
        })
        self.env.cr.commit()
        path = None
        try:
            path, filename, count = self._nsipa_write_export_file()
            with open(path, "rb") as fh:
                data = fh.read()
            Attachment = self.env["ir.attachment"].sudo()
            old = self.nsipa_export_attachment_id
            attachment = Attachment.create({
                "name": filename,
                "datas": base64.b64encode(data),
                "res_model": self._name,
                "res_id": self.id,
                "mimetype": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            })
            self.write({
                "nsipa_export_state": "done",
                "nsipa_export_attachment_id": attachment.id,
                "nsipa_export_progress": _("%s beneficiaries") % "{:,}".format(count),
            })
            if old:
                old.unlink()
            self.env.cr.commit()
            _logger.info("NSIPA: beneficiary export for list %s ready (%s rows)", self.id, count)
        except Exception as e:  # noqa: BLE001 - record the failure on the list, never crash the cron
            self.env.cr.rollback()
            _logger.exception("NSIPA: beneficiary export for list %s failed", self.id)
            self.write({"nsipa_export_state": "failed", "nsipa_export_error": str(e)[:1000]})
            self.env.cr.commit()
        finally:
            if path and os.path.exists(path):
                os.unlink(path)

    def _nsipa_fetch_page(self, wizard, page):
        """One page from the staff-portal API, retried. get_beneficiaries returns an empty page when the API call
        fails, so an empty page before the end counts as a failure."""
        last_total = 0
        for attempt in range(1, PAGE_ATTEMPTS + 1):
            rows, total = _parse_beneficiary_page(wizard.get_beneficiaries(wizard.id, page, PAGE_SIZE, "[]"))
            last_total = total
            if rows:
                return rows, total
            if attempt < PAGE_ATTEMPTS:
                time.sleep(2 * attempt)
        return [], last_total

    def _nsipa_write_export_file(self):
        self.ensure_one()
        program = self.program_id
        cycle = self.disbursement_cycle_id
        target_registry = program.target_registry or "household"
        wizard = self.env["g2p.bgtask.summary.wizard"].sudo().create({
            "beneficiary_list_id": self.id,
            "beneficiary_list_uuid": self.beneficiary_list_id,
            "target_registry": target_registry,
            "list_stage": "disbursement",
            "program_id": program.id,
        })
        expected = self.number_of_registrants or 0

        codes = self.env["g2p.benefit.codes"].sudo().search([])
        code_label = {str(c.id): c.benefit_mnemonic or str(c.id) for c in codes}
        code_unit = {str(c.id): c.measurement_unit or "" for c in codes}
        # Amount columns (fixed before rows are written): the program's transfer types plus any found on page 1.
        first_rows, first_total = self._nsipa_fetch_page(wizard, 1)
        benefit_ids = []
        for code in program.program_benefit_code_ids.mapped("benefit_code_id"):
            if str(code.id) not in benefit_ids:
                benefit_ids.append(str(code.id))
        for row in first_rows:
            for code_id in (row.get("entitlement") or {}):
                if str(code_id) not in benefit_ids:
                    benefit_ids.append(str(code_id))
        columns = HOUSEHOLD_COLUMNS if target_registry == "household" else OTHER_COLUMNS

        program_name = program.program_mnemonic or program.display_name or ""
        cycle_name = cycle.cycle_name if cycle else ""
        version = self.list_number or ""

        fd, path = tempfile.mkstemp(suffix=".xlsx")
        os.close(fd)
        wb = xlsxwriter.Workbook(path, {"constant_memory": True})  # rows are flushed to disk as they are written
        ws = wb.add_worksheet("Approved Beneficiaries")
        title = wb.add_format({"bold": True, "font_size": 14})
        label = wb.add_format({"bold": True, "font_color": "#55615a"})
        head = wb.add_format({"bold": True, "bg_color": "#f4f6f3", "border": 1, "border_color": "#e5e9e4"})
        cell = wb.add_format({"border": 1, "border_color": "#e5e9e4"})
        money = wb.add_format({"border": 1, "border_color": "#e5e9e4", "num_format": "#,##0.##"})
        total_lbl = wb.add_format({"bold": True, "top": 2})
        total_num = wb.add_format({"bold": True, "top": 2, "num_format": "#,##0.##"})
        ws.set_column(0, 0, 8)
        ws.set_column(1, len(columns) + len(benefit_ids), 24)

        ws.write(0, 0, "Approved Disbursement Beneficiaries", title)
        info = [
            ("Program", program_name),
            ("Cycle", cycle_name),
            ("List #", str(version)),
            ("Beneficiaries", "{:,}".format(expected)),
            ("Approved on", fields.Date.to_string(self.approval_date) if self.approval_date else ""),
            ("Prepared on", fields.Datetime.to_string(fields.Datetime.now()) + " UTC"),
        ]
        for i, (k, v) in enumerate(info, start=1):
            ws.write(i, 0, k, label)
            ws.write(i, 1, v)
        hr = len(info) + 2
        headers = ["#"] + [h for h, _k in columns] + [
            "%s (%s)" % (code_label.get(b, b), code_unit[b])
            if code_unit.get(b) and "(" not in code_label.get(b, b) else code_label.get(b, b)
            for b in benefit_ids
        ]
        for c, h in enumerate(headers):
            ws.write(hr, c, h, head)
        ws.freeze_panes(hr + 1, 0)

        totals = [0.0] * len(benefit_ids)
        row_no = 0
        total = None
        page = 1
        while page <= MAX_PAGES:
            rows, page_total = (first_rows, first_total) if page == 1 else self._nsipa_fetch_page(wizard, page)
            if total is None:
                total = page_total or expected
            if not rows:
                break
            for row in rows:
                row_no += 1
                r = hr + row_no
                ws.write_number(r, 0, row_no, cell)
                for c, (_h, key) in enumerate(columns, start=1):
                    value = row.get(key)
                    ws.write(r, c, "" if value is None else str(value), cell)
                entitlement = row.get("entitlement") or {}
                for j, b in enumerate(benefit_ids):
                    amount = entitlement.get(b)
                    try:
                        amount = float(amount) if amount is not None else 0.0
                    except (TypeError, ValueError):
                        amount = 0.0
                    totals[j] += amount
                    ws.write_number(r, 1 + len(columns) + j, amount, money)
            self.write({"nsipa_export_progress": _("%(done)s of %(total)s") % {
                "done": "{:,}".format(row_no), "total": "{:,}".format(total or 0)}})
            self.env.cr.commit()
            if total and row_no >= total:
                break
            page += 1

        wanted = total or expected
        if wanted and row_no < wanted:
            wb.close()
            os.unlink(path)
            raise UserError(_(
                "Only %(got)s of %(expected)s beneficiaries could be retrieved from the staff portal API.",
                got="{:,}".format(row_no), expected="{:,}".format(wanted),
            ))
        if benefit_ids:
            tr = hr + row_no + 1
            ws.write(tr, len(columns), "Total", total_lbl)
            for j, t in enumerate(totals):
                ws.write_number(tr, 1 + len(columns) + j, t, total_num)
        wb.close()

        safe = lambda s: re.sub(r"[^A-Za-z0-9]+", "_", str(s)).strip("_") or "list"
        filename = "%s_%s_List%s_approved_beneficiaries.xlsx" % (safe(program_name), safe(cycle_name), safe(version))
        return path, filename, row_no


class NsipaApprovedBeneficiaryExport(models.TransientModel):
    """Cycle screen: prepare / download button for the approved disbursement list."""

    _inherit = "g2p.bgtask.summary.wizard"

    nsipa_export_state = fields.Selection(EXPORT_STATES, compute="_compute_nsipa_export")
    nsipa_export_progress = fields.Char(compute="_compute_nsipa_export")
    nsipa_export_error = fields.Text(compute="_compute_nsipa_export")

    def _nsipa_list(self):
        self.ensure_one()
        if not self.beneficiary_list_id:
            return self.env["g2p.beneficiary.list"]
        return self.env["g2p.beneficiary.list"].sudo().browse(self.beneficiary_list_id).exists()

    def _compute_nsipa_export(self):
        for wiz in self:
            lst = wiz._nsipa_list()
            wiz.nsipa_export_state = lst.nsipa_export_state if lst else "none"
            wiz.nsipa_export_progress = lst.nsipa_export_progress if lst else False
            wiz.nsipa_export_error = lst.nsipa_export_error if lst else False

    def _nsipa_check_allowed(self, lst):
        if not lst or not lst._nsipa_export_allowed():
            raise UserError(_("The beneficiary list can be downloaded once every approval stage is complete."))

    def action_prepare_beneficiary_download(self):
        self.ensure_one()
        lst = self._nsipa_list()
        self._nsipa_check_allowed(lst)
        lst._nsipa_queue_export()
        return True  # reloads the screen, which now shows "Preparing download"

    def action_refresh_beneficiary_download(self):
        return True

    def action_download_approved_beneficiaries(self):
        self.ensure_one()
        lst = self._nsipa_list()
        self._nsipa_check_allowed(lst)
        if lst.nsipa_export_state != "done" or not lst.nsipa_export_attachment_id:
            raise UserError(_("The download is not ready yet. Please prepare it first."))
        _logger.info("NSIPA: user %s downloaded approved beneficiary list %s", self.env.user.login, lst.id)
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/%s?download=true" % lst.nsipa_export_attachment_id.id,
            "target": "self",
        }
