from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

# Program Status rule (Nigeria): only an Active program can start a NEW enrolment or disbursement cycle.
# Paused / Closed block new cycles only. A cycle that is already running when the program is paused is
# left alone and can be completed (lists, approvals, disbursement inside it are not checked here).

PROGRAM_STATUS_HELP = (
    "Controls whether new enrolment and disbursement cycles can be started for this program.\n"
    "Active: new cycles can be started (Create New Cycle is available).\n"
    "Paused: temporary hold, e.g. during setup, a policy change, funding gap, audit or review. "
    "New cycles cannot be started. A cycle already in progress is not stopped and can be completed. "
    "Set back to Active to resume.\n"
    "Closed: the program has ended. New cycles cannot be started; existing cycles and data are kept "
    "for history and reporting.\n"
    "New programs start as Paused. Set to Active once the program is fully configured."
)


SERVICE_PROVIDERS_HELP = (
    "Records the program's collection policy for beneficiaries.\n"
    "Checked: benefits are meant to be collected only from the agency/warehouse assigned to the "
    "program.\n"
    "Unchecked: beneficiaries may collect benefits from any agency or warehouse in the country.\n"
    "Set when the program is created; it cannot be changed afterwards."
)


class NsipaProgramFieldHelp(models.Model):
    _inherit = "g2p.program.definition"

    # Only help (the "?" tooltip) and default are redeclared; Odoo merges them into the existing field.
    # New programs start Paused so a half-configured program cannot start cycles; set Active to go live.
    program_status = fields.Selection(default="PAUSED", help=PROGRAM_STATUS_HELP)
    service_providers_required = fields.Boolean(help=SERVICE_PROVIDERS_HELP)


class NsipaCycleProgramStatusMixin(models.AbstractModel):
    _name = "nsipa.cycle.program.status.mixin"
    _description = "Block new cycles for programs that are not Active"

    def _nsipa_check_program_active(self):
        for cycle in self:
            program = cycle.program_id
            if program and program.program_status != "ACTIVE":
                status = dict(
                    program._fields["program_status"]._description_selection(self.env)
                ).get(program.program_status, program.program_status or _("not set"))
                raise ValidationError(_(
                    "Program %(program)s is %(status)s. A new cycle can only be started for an Active "
                    "program. Set the program status to Active to start a new cycle.",
                    program=program.program_mnemonic or program.display_name,
                    status=status,
                ))


class NsipaEnrolmentCycleStatusRule(models.Model):
    _name = "g2p.enrollment.cycle"
    _inherit = ["g2p.enrollment.cycle", "nsipa.cycle.program.status.mixin"]

    # Fires on create and if a cycle is moved to another program; NOT when the program's status changes,
    # so running cycles are unaffected by pausing.
    @api.constrains("program_id")
    def _nsipa_constrain_program_active(self):
        self._nsipa_check_program_active()


class NsipaDisbursementCycleStatusRule(models.Model):
    _name = "g2p.disbursement.cycle"
    _inherit = ["g2p.disbursement.cycle", "nsipa.cycle.program.status.mixin"]

    @api.constrains("program_id")
    def _nsipa_constrain_program_active(self):
        self._nsipa_check_program_active()
