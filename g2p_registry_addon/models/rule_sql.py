"""Correct SQL literals for rule domains.

g2p_pbms turns an Odoo domain into SQL that the bg-task service runs on the registry database, so the values have
to be written into the SQL text. Core does that as "'" + str(value) + "'", which breaks:
  * "in" / "not in" (multi-select dropdowns): IN '('THATCH', 'PLASTIC_SHEET')'  -> invalid SQL
  * any value containing a quote (O'Brien) -> broken query / SQL injection
  * numbers and booleans become strings, None becomes 'None'
Here the values are rendered by the database driver (cursor.mogrify), which quotes every type correctly. Used by
the eligibility, entitlement and priority rules and by the Beneficiaries tab search.
"""

import logging

from odoo import api, models
from odoo.tools.safe_eval import safe_eval

from odoo.addons.g2p_registry_type_addon.models import G2PTargetModelMapping

from .household_registry_choices import STORED_VALUES

_logger = logging.getLogger(__name__)


_POSITIVE = {"=": "in", "in": "in"}
_NEGATIVE = {"!=": "not in", "not in": "not in"}


def _expand_option(field, value):
    """Dropdown option key(s) -> every stored spelling (household_registry_choices.STORED_VALUES).
    Values that are not option keys (e.g. typed in the code editor) are kept as they are."""
    options = STORED_VALUES.get(field) or {}
    keys = value if isinstance(value, (list, tuple)) else [value]
    stored = []
    for key in keys:
        for v in options.get(key, [key]):
            if v not in stored:
                stored.append(v)
    return stored


def _normalise_domain(domain):
    out = []
    for leaf in domain:
        if isinstance(leaf, (list, tuple)) and len(leaf) == 3 and leaf[0] in STORED_VALUES:
            field, op, value = leaf
            if op in _POSITIVE:
                leaf = (field, "in", _expand_option(field, value))
            elif op in _NEGATIVE:
                leaf = (field, "not in", _expand_option(field, value))
        out.append(leaf)
    return out


def domain_to_sql(env, target_registry, pbms_domain, full_query=True):
    """Return (sql, error). full_query=True -> SELECT ... FROM ... WHERE ... (rules, ACTIVE records only);
    False -> the bare WHERE condition (beneficiary search), '' when the domain is empty."""
    try:
        domain_value = _normalise_domain(safe_eval(pbms_domain or "[]"))
    except Exception as e:  # noqa: BLE001
        return None, "Invalid domain: %s" % e
    target_model_name = G2PTargetModelMapping.get_target_model_name(target_registry)
    if not target_model_name:
        return None, "Unknown target registry type"
    target_model = env[target_model_name]
    try:
        from_clause, where_clause, params = target_model._where_calc(domain_value).get_sql()
    except Exception as e:  # noqa: BLE001
        return None, "Error calculating query: %s" % e
    if full_query:
        where_str = (" WHERE %s" % where_clause) if where_clause else ""
        query_str = 'SELECT "%s".internal_record_id FROM ' % target_model._table + from_clause + where_str
        query_str = G2PTargetModelMapping.finalize_sql(target_registry, query_str)
    else:
        if not where_clause:
            return "", None
        query_str = G2PTargetModelMapping.finalize_sql(target_registry, where_clause, only_active=False)
    try:
        sql = env.cr.mogrify(query_str, params)
        return (sql.decode() if isinstance(sql, bytes) else sql), None
    except Exception as e:  # noqa: BLE001
        return None, "Error formatting query: %s" % e


def _compute_rule_sql(records):
    for rec in records:
        sql, error = domain_to_sql(rec.env, rec.target_registry, rec.pbms_domain, full_query=True)
        if error:
            _logger.error("%s %s: %s", rec._description, rec.display_name, error)
            rec.sql_query = error.split(":")[0]
        else:
            rec.sql_query = sql
            _logger.info("Query for rule %s: %s", rec.display_name, sql)


def _recompute_rule_sql(model):
    """Rebuild stored queries (called on module upgrade) so rules saved with the old formatting are fixed."""
    records = model.sudo().with_context(active_test=False).search([])
    if records:
        model.env.add_to_compute(model._fields["sql_query"], records)
        records._recompute_recordset(["sql_query"])
        _logger.info("NSIPA: rebuilt SQL of %s %s record(s)", len(records), model._name)


# _get_query is defined on each model (not in a mixin) so it takes precedence over the g2p_pbms method.
class NsipaEligibilityRuleSql(models.Model):
    _inherit = "g2p.eligibility.rule.definition"

    @api.depends("pbms_domain", "target_registry")
    def _get_query(self):
        _compute_rule_sql(self)

    @api.model
    def _nsipa_recompute_rule_sql(self):
        _recompute_rule_sql(self)


class NsipaEntitlementRuleSql(models.Model):
    _inherit = "g2p.entitlement.rule.definition"

    @api.depends("pbms_domain", "target_registry")
    def _get_query(self):
        _compute_rule_sql(self)

    @api.model
    def _nsipa_recompute_rule_sql(self):
        _recompute_rule_sql(self)


class NsipaPriorityRuleSql(models.Model):
    _inherit = "g2p.priority.rule.definition"

    @api.depends("pbms_domain", "target_registry")
    def _get_query(self):
        _compute_rule_sql(self)

    @api.model
    def _nsipa_recompute_rule_sql(self):
        _recompute_rule_sql(self)
