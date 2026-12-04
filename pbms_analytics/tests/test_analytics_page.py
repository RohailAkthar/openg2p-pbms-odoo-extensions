from odoo.tests import HttpCase, tagged

CHECK_RENDERED = """
    const wait = (sel) => new Promise((resolve, reject) => {
        let n = 0;
        const t = setInterval(() => {
            if (document.querySelector(sel)) { clearInterval(t); resolve(); }
            else if (++n > 100) { clearInterval(t); reject(new Error('missing ' + sel)); }
        }, 100);
    });
    wait('.pba_kpi_value').then(() => {
        const n = (sel) => document.querySelectorAll(sel).length;
        const counts = {kpis: n('.pba_kpi_value'), trend: n('.pba_svg path'), donut: n('.pba_donut_svg path'),
                        bars: n('.pba_hrow'), rings: n('.pba_ring'), heat: n('.pba_heat_c')};
        console.log('pba counts ' + JSON.stringify(counts));
        if (counts.kpis === 4 && counts.trend === 2 && counts.donut === 3 && counts.bars === 4
            && counts.rings === 4 && counts.heat === 15) { console.log('test successful'); }
        else { console.error('unexpected counts ' + JSON.stringify(counts)); }
    }).catch((e) => console.error(e.message));
"""

CHECK_DENIED = """
    const t0 = Date.now();
    const t = setInterval(() => {
        const msg = document.querySelector('.pba .pba_msg');
        if (msg && !document.querySelector('.pba_kpi_value')) { clearInterval(t); console.log('test successful'); }
        else if (Date.now() - t0 > 10000) { clearInterval(t); console.error('access message not shown'); }
    }, 100);
"""


@tagged("post_install", "-at_install")
class TestAnalyticsPage(HttpCase):
    def _url(self):
        action = self.env.ref("pbms_analytics.action_pbms_analytics")
        return f"/web#action={action.id}"

    def test_system_admin_sees_dashboard(self):
        group = self.env.ref("pbms_rbac_nigeria.group_system_administration")
        self.env.ref("base.user_admin").groups_id = [(4, group.id)]
        self.browser_js(self._url(), CHECK_RENDERED, login="admin", timeout=60)

    def test_menu_limited_to_system_admin(self):
        menu = self.env.ref("pbms_analytics.menu_pbms_analytics")
        self.assertEqual(menu.groups_id, self.env.ref("pbms_rbac_nigeria.group_system_administration"))

    def test_other_user_sees_no_dashboard(self):
        user = self.env["res.users"].create({
            "name": "Analytics Outsider", "login": "pba_outsider", "password": "pba_outsider",
            "groups_id": [(6, 0, [self.env.ref("base.group_user").id])],
        })
        self.assertNotIn(self.env.ref("pbms_analytics.menu_pbms_analytics"),
                         self.env["ir.ui.menu"].with_user(user).search([]))
        self.browser_js(self._url(), CHECK_DENIED, login="pba_outsider", timeout=60)
