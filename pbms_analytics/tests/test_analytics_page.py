import datetime
from unittest.mock import MagicMock, patch

from odoo import api
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, TransactionCase, tagged

from odoo.addons.pbms_analytics.models import analytics

# Shaped like get_dashboard_data's answer and like prod on 2026-12-10: programme 18 paid through the Bridge,
# programme 16 never reached it.
FIXTURE = {
    "programs": [
        {"id": 16, "mnemonic": "NHWSP", "name": "Household Welfare and Support Programme", "enrolled": 231,
         "latestCycleId": 11, "latestCycleName": "Cycle 2", "envelopeFailed": True, "awaitingApproval": False,
         "statusKey": "bad", "statusLabel": "Sending to bank failed"},
        {"id": 18, "mnemonic": "NSWP", "name": "Welfare Program", "enrolled": 231,
         "latestCycleId": 18, "latestCycleName": "Cycle 5", "envelopeFailed": False, "awaitingApproval": False,
         "statusKey": "ok", "statusLabel": "Paid"},
    ],
    "bridge": {"ok": True, "message": ""},
    "cycles": {
        "18": {"cycleId": "18", "cycleName": "Disbursement Cycle 5", "scheduleDate": "2026-12-10",
               "due": 231, "paid": 77, "returned": 41, "noAccount": 113, "awaiting": 0},
    },
    "history": {
        "18": [
            {"cycleId": "18", "cycleName": "Disbursement Cycle 5", "scheduleDate": "2026-12-10",
             "due": 231, "paid": 77, "returned": 41, "noAccount": 113, "awaiting": 0},
            {"cycleId": "17", "cycleName": "Disbursement Cycle 4", "scheduleDate": "2026-12-07",
             "due": 231, "paid": 80, "returned": 38, "noAccount": 113, "awaiting": 0},
        ],
    },
    "monthly": {
        "all": [{"month": "2026-11", "paid": 90, "amount": 2250000.0}, {"month": "2026-12", "paid": 114, "amount": 6075000.0}],
        "18": [{"month": "2026-11", "paid": 90, "amount": 2250000.0}, {"month": "2026-12", "paid": 114, "amount": 6075000.0}],
    },
}

WAIT = """
    const wait = (test, what) => new Promise((resolve, reject) => {
        let n = 0;
        const t = setInterval(() => {
            if (test()) { clearInterval(t); resolve(); }
            else if (++n > 100) { clearInterval(t); reject(new Error('missing ' + what)); }
        }, 100);
    });
    const all = (sel) => [...document.querySelectorAll(sel)];
    const kpi = (i) => all('.pba_kpi_value')[i].textContent.trim();
"""

CHECK_RENDERED = WAIT + """
    wait(() => all('.pba_kpi_value').length === 4, 'kpis').then(() => {
        if (document.querySelector('#pba_cycle')) { throw new Error('cycle filter shown for all programmes'); }
        const first = {pills: all('.pba_pill').length, rows: all('.pba_table tbody tr').length,
                       donut: all('.pba_donut_svg path').length, trend: all('.pba_svg path').length,
                       enrolled: kpi(0), paid: kpi(1), ytd: kpi(2), noaccount: kpi(3)};
        console.log('pba all ' + JSON.stringify(first));
        if (!(first.pills === 3 && first.rows === 2 && first.donut === 3 && first.trend === 2 && first.enrolled === '462'
              && first.paid === '77' && first.ytd === '₦8.3m' && first.noaccount === '113')) {
            throw new Error('unexpected all-programmes view ' + JSON.stringify(first));
        }
        all('.pba_pill')[1].click();  // programme 16: never reached the Bridge
        return wait(() => kpi(0) === '231' && kpi(1) === '—', 'programme 16 view');
    }).then(() => {
        const off = all('.pba_table tbody tr.pba_row_off').length;
        const msg = document.querySelector('.pba_card.pba_w1 .pba_msg');
        if (off !== 1 || !msg || !document.querySelector('#pba_cycle').disabled) {
            throw new Error('programme 16 view: off=' + off + ' msg=' + Boolean(msg));
        }
        all('.pba_pill')[2].click();  // programme 18: two cycles in the Bridge
        return wait(() => document.querySelector('#pba_cycle') && all('#pba_cycle option').length === 2 && kpi(1) === '77',
                    'cycle filter for programme 18');
    }).then(() => {
        const sel = document.querySelector('#pba_cycle');
        sel.value = '17';
        sel.dispatchEvent(new Event('change'));
        return wait(() => kpi(1) === '80' && document.querySelector('.pba_meta').textContent.includes('Disbursement Cycle 4'),
                    'past cycle figures');
    }).then(() => {
        all('.pba_pill')[0].click();  // back to all programmes: latest cycles again, no cycle filter
        return wait(() => kpi(1) === '77' && !document.querySelector('#pba_cycle'), 'all programmes again');
    }).then(() => {
        console.log('test successful');
    }).catch((e) => console.error(e.message));
"""

CHECK_BRIDGE_UNAVAILABLE = WAIT + """
    wait(() => all('.pba_kpi_value').length === 4 && document.querySelector('.pba_bridge_msg'), 'page').then(() => {
        const msg = document.querySelector('.pba_bridge_msg').textContent;
        if (!msg.includes('Payment figures unavailable') || document.querySelector('.pba_donut_svg')) {
            throw new Error('Bridge unavailable state not shown: ' + msg);
        }
        console.log('test successful');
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


def _make_admin(env):
    group = env.ref("pbms_rbac_nigeria.group_system_administration")
    env.ref("base.user_admin").groups_id = [(4, group.id)]


@tagged("post_install", "-at_install")
class TestAnalyticsPage(HttpCase):
    def _url(self):
        action = self.env.ref("pbms_analytics.action_pbms_analytics")
        return f"/web#action={action.id}"

    def test_system_admin_sees_dashboard_and_filters(self):
        _make_admin(self.env)
        with patch.object(analytics.PbmsAnalytics, "get_dashboard_data", api.model(lambda self: FIXTURE)):
            self.browser_js(self._url(), CHECK_RENDERED, login="admin", timeout=60)

    def test_bridge_unavailable_still_renders(self):
        _make_admin(self.env)
        with patch.object(analytics, "_bridge_db_connect", return_value=None):
            self.browser_js(self._url(), CHECK_BRIDGE_UNAVAILABLE, login="admin", timeout=60)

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


@tagged("post_install", "-at_install")
class TestAnalyticsData(TransactionCase):
    def test_server_refuses_other_users(self):
        user = self.env["res.users"].create({
            "name": "Analytics Outsider 2", "login": "pba_outsider2",
            "groups_id": [(6, 0, [self.env.ref("base.group_user").id])],
        })
        with self.assertRaises(AccessError):
            self.env["pbms.analytics"].with_user(user).get_dashboard_data()

    def test_without_bridge_returns_pbms_figures_only(self):
        _make_admin(self.env)
        with patch.object(analytics, "_bridge_db_connect", return_value=None):
            data = self.env["pbms.analytics"].with_user(self.env.ref("base.user_admin")).get_dashboard_data()
        self.assertFalse(data["bridge"]["ok"])
        self.assertIn("not configured", data["bridge"]["message"])
        self.assertEqual((data["cycles"], data["history"], data["monthly"]), ({}, {}, {"all": []}))
        active = self.env["g2p.program.definition"].sudo().search([("program_status", "=", "ACTIVE")])
        self.assertEqual(len(data["programs"]), len(active))
        for prog in data["programs"]:
            self.assertIn("statusKey", prog)
            self.assertEqual(prog["name"], prog["mnemonic"])  # same name as everywhere else in PBMS

    def test_bridge_figures(self):
        cursor = MagicMock()
        cursor.fetchall.side_effect = [
            [(18, "999918", "CYC5", datetime.date(2026, 12, 10), 231, 77, 41, 113),
             (18, "999917", "CYC4", datetime.date(2026, 12, 7), 231, 80, 38, 105)],
            [("2026-12", 18, 114, 6075000.0), ("2026-12", None, 114, 6075000.0)],
        ]
        conn = MagicMock()
        conn.cursor.return_value.__enter__.return_value = cursor
        with patch.object(analytics, "_bridge_db_connect", return_value=conn):
            res = self.env["pbms.analytics"]._bridge_figures()
        self.assertTrue(res["bridge"]["ok"])
        # No PBMS cycle with these ids, so the Bridge cycle code is the name.
        self.assertEqual(res["cycles"]["18"], {
            "cycleId": "999918", "cycleName": "CYC5", "scheduleDate": "2026-12-10",
            "due": 231, "paid": 77, "returned": 41, "noAccount": 113, "awaiting": 0,
        })
        self.assertEqual([c["cycleId"] for c in res["history"]["18"]], ["999918", "999917"])
        self.assertEqual(res["history"]["18"][1]["awaiting"], 8)
        self.assertEqual(res["monthly"]["all"], [{"month": "2026-12", "paid": 114, "amount": 6075000.0}])
        self.assertEqual(res["monthly"]["18"], [{"month": "2026-12", "paid": 114, "amount": 6075000.0}])
        self.assertEqual(cursor.execute.call_args_list[0].args[1], {"benefit_type": "CASH_DIGITAL"})
        conn.close.assert_called_once()

    def test_cycle_names_come_from_pbms(self):
        dc = self.env["g2p.disbursement.cycle"].sudo().search([("cycle_name", "!=", False)], limit=1)
        if not dc:
            self.skipTest("no disbursement cycle in this database")
        cursor = MagicMock()
        cursor.fetchall.side_effect = [[(dc.program_id.id, str(dc.id), "BRIDGE-CODE", None, 1, 1, 0, 0)], []]
        conn = MagicMock()
        conn.cursor.return_value.__enter__.return_value = cursor
        with patch.object(analytics, "_bridge_db_connect", return_value=conn):
            res = self.env["pbms.analytics"]._bridge_figures()
        self.assertEqual(res["cycles"][str(dc.program_id.id)]["cycleName"], dc.cycle_name)

    def test_bridge_read_error_is_reported_not_raised(self):
        conn = MagicMock()
        conn.cursor.return_value.__enter__.return_value.execute.side_effect = Exception("relation does not exist")
        with patch.object(analytics, "_bridge_db_connect", return_value=conn):
            res = self.env["pbms.analytics"]._bridge_figures()
        self.assertFalse(res["bridge"]["ok"])
        self.assertIn("relation does not exist", res["bridge"]["message"])

    def test_status_rules(self):
        def prog(**kw):
            base = {"id": 1, "latestCycleId": 5, "envelopeFailed": False, "awaitingApproval": False}
            base.update(kw)
            return base
        cyc = lambda **kw: {"1": dict({"cycleId": "5", "awaiting": 0}, **kw)}
        cases = [
            (prog(awaitingApproval=True), cyc(), "Awaiting approval"),
            (prog(envelopeFailed=True), {}, "Sending to bank failed"),
            (prog(envelopeFailed=True), cyc(), "Paid"),                     # failed retry, but the envelope reached the Bridge
            (prog(), {}, "No payments yet"),
            (prog(), cyc(awaiting=12), "Payment in progress"),
            (prog(), cyc(), "Paid"),
        ]
        for p, cycles, label in cases:
            self.env["pbms.analytics"]._set_status([p], cycles)
            self.assertEqual(p["statusLabel"], label, p)
