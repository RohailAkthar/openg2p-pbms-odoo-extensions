import logging

from odoo import models

from .rule_sql import domain_to_sql

_logger = logging.getLogger(__name__)


class G2PBgTaskSummaryWizardBeneficiarySearch(models.TransientModel):
    """Beneficiaries tab search: the domain is turned into a WHERE condition for the staff-portal API with values
    rendered by the database driver (rule_sql.domain_to_sql), so quotes and "in" lists are quoted correctly."""

    _inherit = "g2p.bgtask.summary.wizard"

    def _build_sql_query(self, odoo_domain, target_registry):
        sql, error = domain_to_sql(self.env, target_registry, odoo_domain, full_query=False)
        if error:
            _logger.error("Beneficiary search: %s", error)
            return error.split(":")[0], "internal_record_id"
        _logger.info("Query: %s", sql)
        return sql, "internal_record_id"
