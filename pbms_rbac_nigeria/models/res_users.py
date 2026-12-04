from odoo import SUPERUSER_ID, api, models

# PBMS roles shown on a user's Access Rights tab (the OpenG2P high-level groups and ours).
PBMS_ROLES = [
    "pbms_rbac_nigeria.group_system_administration",
    "g2p_pbms.group_program_super_administration",
    "g2p_pbms.group_program_administration",
    "g2p_pbms.group_enrolment_operation",
    "g2p_pbms.group_enrolment_verification",
    "g2p_pbms.group_enrolment_approval",
    "g2p_pbms.group_disbursement_operation",
    "g2p_pbms.group_disbursement_verification",
    "g2p_pbms.group_disbursement_approval",
    "g2p_pbms.group_geography_operation",
    "g2p_pbms.group_service_provider_operation",
    "g2p_pbms.group_audit_operation",
    "g2p_pbms.group_enrolment_1",
    "g2p_pbms.group_enrolment_2",
    "g2p_pbms.group_disbursement_1",
    "g2p_pbms.group_disbursement_2",
]
# Approval rights that must come from an approving role (stage or approval roles), not from Program Manager.
APPROVER_GROUPS = ["g2p_pbms.group_enrolment_approver", "g2p_pbms.group_disbursement_approver"]
# Odoo administrator rights: only System Administration grants them.
SYSTEM_GROUPS = ["base.group_system", "base.group_erp_manager"]


class ResUsers(models.Model):
    _inherit = "res.users"

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        users._pbms_rbac_resync_roles()
        return users

    def write(self, vals):
        res = super().write(vals)
        if not self.env.context.get("pbms_rbac_resync") and any(
            key == "groups_id" or key.startswith(("in_group_", "sel_groups_")) for key in vals
        ):
            self._pbms_rbac_resync_roles()
        return res

    def _pbms_rbac_groups(self, xmlids):
        groups = self.env["res.groups"]
        for xmlid in xmlids:
            groups |= self.env.ref(xmlid, raise_if_not_found=False) or groups
        return groups

    @api.model
    def _pbms_rbac_resync_roles(self):
        """Odoo never takes an implied group off a user when the implication is removed or the
        role is unticked. Remove from PBMS staff (users holding a PBMS role):
        * approval rights that none of their roles grants any more (Program Manager no longer does);
        * Odoo administrator rights unless they hold System Administration.
        Called on an empty recordset (module update), it checks every internal user. The built-in
        administrator and the superuser are never changed."""
        roles = self._pbms_rbac_groups(PBMS_ROLES)
        approvers = self._pbms_rbac_groups(APPROVER_GROUPS)
        system = self._pbms_rbac_groups(SYSTEM_GROUPS)
        sysadmin = self.env.ref("pbms_rbac_nigeria.group_system_administration", raise_if_not_found=False)
        admin = self.env.ref("base.user_admin", raise_if_not_found=False)
        users = self or self.with_context(active_test=False).search([("share", "=", False)])
        for user in users.sudo():
            if user.id == SUPERUSER_ID or user == admin:
                continue
            held = user.groups_id & roles
            if not held:
                continue
            covered = held | held.mapped("trans_implied_ids")
            remove = (user.groups_id & approvers) - covered
            if not sysadmin or sysadmin not in user.groups_id:
                remove |= user.groups_id & system
            if remove:
                user.with_context(pbms_rbac_resync=True).write({"groups_id": [(3, g.id) for g in remove]})
