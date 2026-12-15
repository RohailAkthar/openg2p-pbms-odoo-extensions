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

    # cycle_mnemonic is what the disbursement worker sends to the G2P Bridge as the envelope's cycle name (and it
    # is the cycle's display name). Core computes it as "Disbursement Cycle N" only, ignoring the typed name.
    # Use the typed name; keep "Disbursement Cycle N" when the name was left as the default "Cycle N".
    @api.depends("cycle_number", "cycle_name")
    def _compute_cycle_mnemonic(self):
        for rec in self:
            default_name = "Cycle %s" % rec.cycle_number if rec.cycle_number else ""
            name = (rec.cycle_name or "").strip()
            if name and name != default_name:
                rec.cycle_mnemonic = name
            else:
                rec.cycle_mnemonic = "Disbursement Cycle %s" % rec.cycle_number if rec.cycle_number else ""
