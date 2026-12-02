import logging

from odoo import api, models
from odoo.tools.safe_eval import safe_eval

_logger = logging.getLogger(__name__)


def _escape_sql_literal(value):
    """g2p_pbms _build_sql_query inlines domain values into the SQL text as "'" + str(value) + "'" (the query
    runs in the registry database via the staff-portal API, so it cannot use bind parameters). A single quote
    in a value would end the literal: double it, as SQL requires."""
    if isinstance(value, str):
        return value.replace("'", "''")
    if isinstance(value, (list, tuple)):
        return type(value)(_escape_sql_literal(v) for v in value)
    return value


class G2PBgTaskSummaryWizardBeneficiarySearch(models.TransientModel):
    _inherit = "g2p.bgtask.summary.wizard"

    @api.model
    def _escape_beneficiary_domain(self, odoo_domain):
        try:
            domain = safe_eval(odoo_domain or "[]")
        except Exception:  # noqa: BLE001 - let the original method report the invalid domain
            return odoo_domain
        escaped = []
        for leaf in domain:
            if isinstance(leaf, (list, tuple)) and len(leaf) == 3:
                leaf = [leaf[0], leaf[1], _escape_sql_literal(leaf[2])]
            escaped.append(leaf)
        return repr(escaped)

    def get_beneficiaries(self, wizard_id, page, page_size, odoo_domain):
        return super().get_beneficiaries(wizard_id, page, page_size, self._escape_beneficiary_domain(odoo_domain))
