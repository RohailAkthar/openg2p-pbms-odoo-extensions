from odoo import api, fields, models


class G2PDisbursementCycleName(models.Model):
    """Keep the disbursement cycle name the user types in the create form.

    Core g2p_pbms computes cycle_name from cycle_number ("Cycle N") and overwrites whatever name the create
    wizard passes in. Here the name is kept when one is given, and "Cycle N" is used only when it is left blank
    (as enrolment cycles already do).
    """

    _inherit = "g2p.disbursement.cycle"

    cycle_name = fields.Char(readonly=False)

    @api.depends("cycle_number")
    def _compute_cycle_name(self):
        for rec in self:
            if not rec.cycle_name:
                rec.cycle_name = "Cycle %s" % rec.cycle_number if rec.cycle_number else ""
