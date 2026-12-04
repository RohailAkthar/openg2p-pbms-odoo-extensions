from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """One-time move to the three personas: everyone who was a Program Super Administrator before
    (now Program Manager) also gets System Administration, so nobody loses the ADMINISTRATION
    section on upgrade. Untick whichever of the two roles does not fit each person afterwards."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    manager = env.ref("g2p_pbms.group_program_super_administration")
    sysadmin = env.ref("pbms_rbac_nigeria.group_system_administration")
    users = manager.users.filtered(lambda u: u.id != SUPERUSER_ID)
    if users:
        users.write({"groups_id": [(4, sysadmin.id)]})
