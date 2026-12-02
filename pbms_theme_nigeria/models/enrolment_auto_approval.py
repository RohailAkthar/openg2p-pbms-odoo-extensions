import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class NsipaEnrolmentAutoApproval(models.Model):
    """Enrolment lists need no human approval when the program has no ENROLMENT workflow stages. The list is
    settled automatically once the bg-task service has finished generating it (eligibility_process_status, shown
    as "Resolution Status"):

      pending / processing (incl. the worker's retries) -> list stays PENDING, cycle stays open
      complete -> APPROVED, "Approved Final Enrolment" (cycle locks; disbursement can use this list)
      failed   -> REJECTED (worker gave up after its max attempts); the cycle stays open so a new version can be
                  created. The worker's error stays in eligibility_latest_error_code.

    The bg-task service writes the status straight to the database, so Odoo is not notified: lists are settled by
    a cron (data/enrolment_settle_cron.xml) and whenever a list / cycle is opened.
    Programs WITH enrolment stages and all disbursement lists keep the normal approval workflow.
    """

    _inherit = "g2p.beneficiary.list"

    def _nsipa_programs_with_enrolment_stages(self, programs):
        stages = self.env["g2p.workflow.stage.definition"].sudo().search([
            ("program_id", "in", programs.ids),
            ("cycle_type", "=", "ENROLMENT"),
        ])
        return stages.mapped("program_id")

    def _nsipa_settle_enrolment_lists(self):
        """Approve / reject finished, still-PENDING enrolment lists of programs without enrolment stages.
        Works on `self` when given, otherwise on every such list. Returns the lists that were settled."""
        lists = self.sudo() if self else self.sudo().search([])
        lists = lists.filtered(
            lambda l: l.list_stage == "enrollment"
            and l.program_id
            and l.workflow_approval_status == "PENDING"
            and not l.pending_stage_ids
            and l.eligibility_process_status in ("complete", "failed")
        )
        if not lists:
            return lists
        staged = self._nsipa_programs_with_enrolment_stages(lists.mapped("program_id"))
        lists = lists.filtered(lambda l: l.program_id not in staged)
        today = fields.Date.context_today(self)
        for lst in lists:
            if lst.eligibility_process_status == "complete":
                lst.write({
                    "workflow_approval_status": "APPROVED",
                    "list_workflow_status": "approved_final_enrolment",
                    "envelope_creation_status": "not_applicable",
                    "approval_date": today,
                })
                if lst.enrollment_cycle_id:
                    lst.enrollment_cycle_id.write({"approved_for_enrollment": True})
                _logger.info("NSIPA: enrolment list %s auto-approved (generation complete)", lst.id)
            else:
                lst.write({"workflow_approval_status": "REJECTED"})
                _logger.warning(
                    "NSIPA: enrolment list %s auto-rejected (generation failed: %s)",
                    lst.id,
                    lst.eligibility_latest_error_code,
                )
        return lists

    @api.model
    def _nsipa_cron_settle_enrolment_lists(self):
        domain = [
            ("list_stage", "=", "enrollment"),
            ("workflow_approval_status", "=", "PENDING"),
            ("eligibility_process_status", "in", ("complete", "failed")),
        ]
        self.sudo().search(domain)._nsipa_settle_enrolment_lists()

    def action_open_summary_wizard(self):
        # Settle on open so users see the final state without waiting for the cron.
        self._nsipa_settle_enrolment_lists()
        return super().action_open_summary_wizard()


class NsipaCycleScreenGenerationError(models.TransientModel):
    """Cycle screen (summary wizard): explain why an enrolment list was auto-rejected."""

    _inherit = "g2p.bgtask.summary.wizard"

    nsipa_generation_error = fields.Text(compute="_compute_nsipa_generation_error")

    _NSIPA_ERROR_MAX_LEN = 600

    def _compute_nsipa_generation_error(self):
        BeneficiaryList = self.env["g2p.beneficiary.list"].sudo()
        for wiz in self:
            lst = BeneficiaryList.browse(wiz.beneficiary_list_id).exists() if wiz.beneficiary_list_id else False
            if not (
                lst
                and lst.list_stage == "enrollment"
                and lst.eligibility_process_status == "failed"
                and lst.workflow_approval_status == "REJECTED"
            ):
                wiz.nsipa_generation_error = False
                continue
            error = (lst.eligibility_latest_error_code or "").strip() or "No error details were recorded."
            if len(error) > self._NSIPA_ERROR_MAX_LEN:
                error = error[: self._NSIPA_ERROR_MAX_LEN].rstrip() + "…"
            attempts = lst.eligibility_number_of_attempts
            wiz.nsipa_generation_error = (
                "List generation failed%s and the list was rejected automatically. "
                "Use Create New Version to try again.\nError: %s"
                % (" after %s attempt(s)" % attempts if attempts else "", error)
            )


class NsipaEnrolmentCycleSettle(models.Model):
    _inherit = "g2p.enrollment.cycle"

    def action_open_view(self):
        if self.current_list_id:
            self.current_list_id._nsipa_settle_enrolment_lists()
        return super().action_open_view()

    def action_create_new_list(self):
        # A failed list may not have been settled yet; settle first so "Create New Version" is allowed.
        if self.current_list_id:
            self.current_list_id._nsipa_settle_enrolment_lists()
        return super().action_create_new_list()
