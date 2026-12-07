"""
Default sponsor bank for NSIPA, configured in code (the Sponsor Banks menu is hidden in the NSIPA UI).

The G2P Bridge reads a program's sponsor bank from g2p_warehouse_program_benefit_codes: the row for the
disbursement's (program, benefit code) gives the bank (warehouse_mnemonic, which must match the Bridge bank
connector code) and the program account ("Custom Data", e.g. #ACCOUNT#NSIPA0001#BRANCH#MAIN#TYPE#CURRENT#).

This module:
  - creates the sponsor bank (g2p.warehouse, is_sponsor_bank) if no warehouse has its mnemonic yet;
  - links it to every cash benefit code of every program, now (on module install/upgrade) and whenever a cash
    benefit code is added to a program later.
A (program, benefit code) that already has a sponsor bank / warehouse row is left untouched, so a bank configured
by hand is never overridden.

Values come from System Parameters (Settings > Technical > System Parameters), seeded by g2p_registry_addon/data/sponsor_bank.xml:
  g2p_registry_addon.sponsor_bank_name         default "Example Bank"
  g2p_registry_addon.sponsor_bank_mnemonic     default "EXAMPLE-BANK"
  g2p_registry_addon.sponsor_bank_custom_data  default "#ACCOUNT#NSIPA0001#BRANCH#MAIN#TYPE#CURRENT#"
"""

import logging

from odoo import api, models

_logger = logging.getLogger(__name__)

_PARAM = "g2p_registry_addon.sponsor_bank_%s"
_DEFAULTS = {
    "name": "Example Bank",
    "mnemonic": "EXAMPLE-BANK",
    "custom_data": "#ACCOUNT#NSIPA0001#BRANCH#MAIN#TYPE#CURRENT#",
}
_CASH_TYPES = ("CASH_DIGITAL", "CASH_PHYSICAL")


class G2PProgramBenefitCodes(models.Model):
    _inherit = "g2p.program.benefit.codes"

    # Same single-vals signature as g2p_pbms; super() accepts a dict or a list.
    @api.model
    def create(self, vals):
        records = super().create(vals)
        records._nsipa_link_default_sponsor_bank()
        return records

    @api.model
    def _nsipa_sponsor_bank_param(self, key):
        value = self.env["ir.config_parameter"].sudo().get_param(_PARAM % key)
        return (value or "").strip() or _DEFAULTS[key]

    @api.model
    def _nsipa_get_default_sponsor_bank(self):
        """The default sponsor bank, created when no warehouse has its mnemonic yet."""
        Warehouse = self.env["g2p.warehouse"].sudo()
        mnemonic = self._nsipa_sponsor_bank_param("mnemonic")
        bank = Warehouse.search([("warehouse_mnemonic", "=", mnemonic)], limit=1)
        if not bank:
            bank = Warehouse.create(
                {
                    "name": self._nsipa_sponsor_bank_param("name"),
                    "warehouse_mnemonic": mnemonic,
                    "is_sponsor_bank": True,
                }
            )
            _logger.info("NSIPA: created default sponsor bank %s", mnemonic)
        return bank

    def _nsipa_link_default_sponsor_bank(self):
        cash_codes = self.sudo().filtered(lambda r: r.benefit_type in _CASH_TYPES)
        if not cash_codes:
            return
        bank = self._nsipa_get_default_sponsor_bank()
        custom_data = self._nsipa_sponsor_bank_param("custom_data")
        Link = self.env["g2p.warehouse.program.benefit.codes"].sudo()
        for pbc in cash_codes:
            already = Link.search_count(
                [("program_id", "=", pbc.program_id.id), ("benefit_code_id", "=", pbc.benefit_code_id.id)]
            )
            if already:
                continue  # the Bridge uses the first row per (program, benefit code): keep what exists
            Link.create(
                {
                    "warehouse_id": bank.id,
                    "program_id": pbc.program_id.id,
                    "benefit_code_id": pbc.benefit_code_id.id,
                    "additional_info": custom_data,
                }
            )
            _logger.info(
                "NSIPA: linked sponsor bank %s to program %s / benefit code %s",
                bank.warehouse_mnemonic,
                pbc.program_id.program_mnemonic,
                pbc.benefit_code_id.benefit_mnemonic,
            )

    @api.model
    def _nsipa_setup_default_sponsor_bank(self):
        """Called from data/sponsor_bank.xml on every install/upgrade. Idempotent."""
        self._nsipa_get_default_sponsor_bank()
        self.search([("benefit_type", "in", _CASH_TYPES)])._nsipa_link_default_sponsor_bank()
