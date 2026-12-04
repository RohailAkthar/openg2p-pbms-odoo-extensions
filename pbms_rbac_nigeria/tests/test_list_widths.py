from odoo.tests import HttpCase, tagged

# The list header must span the whole card for every persona, even when a role-hidden
# column (Edit, Create New Cycle) is missing.
CHECK_FILL = """
    const t0 = Date.now();
    const t = setInterval(() => {
        const tbl = document.querySelector('.o_list_table');
        if (!tbl && Date.now() - t0 < 15000) { return; }
        clearInterval(t);
        if (!tbl) { console.error('list did not load'); return; }
        const sum = [...tbl.querySelectorAll('thead th')].reduce((s, th) => s + th.getBoundingClientRect().width, 0);
        const fill = 100 * sum / tbl.getBoundingClientRect().width;
        const cols = [...tbl.querySelectorAll('thead th')].map(th => (th.dataset.name || 'btn') + ':' + Math.round(100 * th.getBoundingClientRect().width / tbl.getBoundingClientRect().width)).join(',');
        console.log('list widths ' + location.hash + ' fill=' + Math.round(fill) + ' ' + cols);
        if (fill > 99) { console.log('test successful'); } else { console.error('header fills only ' + Math.round(fill) + ' percent: ' + cols); }
    }, 300);
"""


@tagged("post_install", "-at_install")
class TestListWidths(HttpCase):
    def _check(self, role_xmlid, login):
        ref = self.env.ref
        self.env["res.users"].create({
            "name": login, "login": login, "password": login,
            "groups_id": [(6, 0, [ref("base.group_user").id, ref(role_xmlid).id])],
        })
        urls = [f"/web#action={ref(a).id}" for a in (
            "g2p_pbms.action_g2p_programs_config", "g2p_pbms.action_g2p_programs_enrolment_cycles",
            "g2p_pbms.action_g2p_programs_disbursement_cycles")]
        # A program's cycle list (the page reached with "View").
        program = self.env["g2p.program.definition"].search([], limit=1)
        for model in ("g2p.enrollment.cycle", "g2p.disbursement.cycle"):
            action = self.env["ir.actions.act_window"].create({
                "name": "Cycles", "res_model": model, "view_mode": "tree,form",
                "domain": f"[('program_id', '=', {program.id})]",
            })
            urls.append(f"/web#action={action.id}&model={model}&view_type=list")
        for url in urls:
            self.browser_js(url, CHECK_FILL, login=login, timeout=60)

    def test_system_admin_lists_fill_width(self):
        self._check("pbms_rbac_nigeria.group_system_administration", "pbms_width_sa")

    def test_program_manager_lists_fill_width(self):
        self._check("g2p_pbms.group_program_super_administration", "pbms_width_pm")
