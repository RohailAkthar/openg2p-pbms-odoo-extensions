from odoo.exceptions import AccessError
from odoo.tests import HttpCase, tagged

# In the browser: wait for the page, then report whether the ADMINISTRATION section and a
# "Create New Cycle" button are present.
CHECK_PAGE = """
    const t0 = Date.now();
    const t = setInterval(() => {
        const ready = document.querySelector('.o_list_view, .o_view_nocontent');
        if (!ready && Date.now() - t0 < 15000) { return; }
        clearInterval(t);
        if (!ready) { console.error('page did not load'); return; }
        const admin = !!document.querySelector('.nsipa_admin');
        const create = !!document.querySelector("button[name='action_open_create_cycle_wizard']");
        const ok = admin === %(admin)s && (%(create)s === null || create === %(create)s);
        console.log('pbms personas page admin=' + admin + ' create=' + create);
        if (ok) { console.log('test successful'); } else { console.error('unexpected admin=' + admin + ' create=' + create); }
    }, 200);
"""

# No create button of either kind on a list page (disbursement or programs).
CHECK_PAGE_ANY = """
    const t0 = Date.now();
    const t = setInterval(() => {
        const ready = document.querySelector('.o_list_view, .o_view_nocontent, .o_kanban_view');
        const err = document.querySelector('.o_error_dialog');
        if (!ready && !err && Date.now() - t0 < 15000) { return; }
        clearInterval(t);
        if (err || !ready) { console.error('page did not load: ' + (err ? err.innerText : 'timeout')); return; }
        const admin = !!document.querySelector('.nsipa_admin');
        const create = !!document.querySelector("button[name='action_open_create_disbursement_cycle_wizard'], button[name='action_open_create_cycle_wizard']");
        if (admin === %(admin)s && !create) { console.log('test successful'); } else { console.error('unexpected admin=' + admin + ' create=' + create); }
    }, 200);
"""

CHECK_FORM = """
    const t0 = Date.now();
    const t = setInterval(() => {
        const ready = document.querySelector('.o_form_view');
        const err = document.querySelector('.o_error_dialog');
        if (!ready && !err && Date.now() - t0 < 15000) { return; }
        clearInterval(t);
        if (err || !ready) { console.error('form did not load: ' + (err ? err.innerText : 'timeout')); return; }
        setTimeout(() => {
            const err2 = document.querySelector('.o_error_dialog');
            if (err2) { console.error('error after load: ' + err2.innerText); } else { console.log('test successful'); }
        }, 1500);
    }, 200);
"""

# A program's cycle list (reached via "View"): is the header "+ Create New Cycle" button shown?
CHECK_CYCLE_HEADER = """
    const t0 = Date.now();
    const t = setInterval(() => {
        const header = document.querySelector('.nsipa_programs_header .nsipa_refresh_btn');
        const err = document.querySelector('.o_error_dialog');
        if (!header && !err && Date.now() - t0 < 15000) { return; }
        clearInterval(t);
        if (err || !header) { console.error('page did not load: ' + (err ? err.innerText : 'timeout')); return; }
        const create = !!document.querySelector('.nsipa_programs_header .nsipa_new_btn, .o_list_button_add_enrollment_cycle, .o_list_button_add_disbursement_cycle');
        if (create === %(create)s) { console.log('test successful'); } else { console.error('unexpected create=' + create); }
    }, 200);
"""


@tagged("post_install", "-at_install")
class TestPersonas(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ref = cls.env.ref
        cls.sysadmin_group = ref("pbms_rbac_nigeria.group_system_administration")
        cls.manager_group = ref("g2p_pbms.group_program_super_administration")
        base_user = ref("base.group_user")

        def user(login, group):
            return cls.env["res.users"].create({
                "name": login, "login": login, "password": login,
                "groups_id": [(6, 0, [base_user.id, group.id])],
            })

        cls.sysadmin = user("pbms_sysadmin", cls.sysadmin_group)
        cls.manager = user("pbms_manager", cls.manager_group)
        cls.finance = user("pbms_finance", ref("g2p_pbms.group_disbursement_1"))

    def _has(self, user, xmlid):
        return self.env.ref(xmlid) in user.groups_id

    def _visible(self, user, xmlid):
        menu = self.env.ref(xmlid)
        return bool(self.env["ir.ui.menu"].with_user(user).search([("id", "=", menu.id)]))

    def _new_program_vals(self, mnemonic):
        Program = self.env["g2p.program.definition"]
        registry = Program._fields["target_registry"].get_values(self.env)[0]
        return {"program_mnemonic": mnemonic, "description": mnemonic, "target_registry": registry, "program_status": "ACTIVE"}

    # ---- labels ----
    def test_role_labels(self):
        self.assertEqual(self.manager_group.name, "Program Manager")
        self.assertEqual(self.sysadmin_group.name, "System Administration")

    # ---- System Administration ----
    def test_system_admin_rights(self):
        u = self.sysadmin
        self.assertTrue(self._has(u, "base.group_system"))
        for xmlid in ("g2p_pbms.group_program_viewer", "g2p_pbms.group_enrolment_viewer", "g2p_pbms.group_disbursement_viewer"):
            self.assertTrue(self._has(u, xmlid), xmlid)
        for xmlid in ("g2p_pbms.group_program_editor", "g2p_pbms.group_enrolment_editor", "g2p_pbms.group_disbursement_editor",
                      "g2p_pbms.group_enrolment_approver", "g2p_pbms.group_disbursement_approver"):
            self.assertFalse(self._has(u, xmlid), xmlid)
        for xmlid in ("g2p_pbms.menu_g2p_programs", "g2p_pbms.menu_g2p_enrollment_cycles", "g2p_pbms.menu_g2p_disbursement_cycles",
                      "pbms_analytics.menu_pbms_analytics", "base.menu_administration"):
            self.assertTrue(self._visible(u, xmlid), xmlid)
        self.assertFalse(self._visible(u, "g2p_pbms.menu_g2p_approval_queue"))
        Program = self.env["g2p.program.definition"]
        self.assertEqual(Program.with_user(u).search_count([]), Program.sudo().search_count([]))
        with self.assertRaises(AccessError):
            Program.with_user(u).create(self._new_program_vals("PBMS-SA-TEST"))

    def test_saving_system_admin_keeps_view_rights(self):
        self.sysadmin.write({"name": "Renamed admin", "groups_id": [(4, self.env.ref("base.group_user").id)]})
        self.assertTrue(self._has(self.sysadmin, "g2p_pbms.group_program_viewer"))
        self.assertTrue(self._has(self.sysadmin, "base.group_system"))

    def test_unticking_system_admin_removes_admin_rights(self):
        self.sysadmin.write({"groups_id": [(3, self.sysadmin_group.id)]})
        self.assertFalse(self._has(self.sysadmin, "base.group_system"))
        self.assertFalse(self._has(self.sysadmin, "base.group_erp_manager"))

    def test_unticking_system_admin_in_the_form(self):
        # The Access Rights form saves role checkboxes as in_group_<id> fields.
        self.sysadmin.write({f"in_group_{self.sysadmin_group.id}": False})
        self.assertFalse(self._has(self.sysadmin, "pbms_rbac_nigeria.group_system_administration"))
        self.assertFalse(self._has(self.sysadmin, "base.group_system"))
        self.assertFalse(self._has(self.sysadmin, "base.group_erp_manager"))

    # ---- Program Manager ----
    def test_program_manager_rights(self):
        u = self.manager
        for xmlid in ("base.group_system", "base.group_erp_manager",
                      "g2p_pbms.group_enrolment_approver", "g2p_pbms.group_disbursement_approver"):
            self.assertFalse(self._has(u, xmlid), xmlid)
        for xmlid in ("g2p_pbms.group_program_editor", "g2p_pbms.group_enrolment_editor",
                      "g2p_pbms.group_disbursement_editor", "g2p_pbms.group_beneficiary_list_editor"):
            self.assertTrue(self._has(u, xmlid), xmlid)
        for xmlid in ("g2p_pbms.menu_g2p_programs", "g2p_pbms.menu_g2p_enrollment_cycles", "g2p_pbms.menu_g2p_disbursement_cycles"):
            self.assertTrue(self._visible(u, xmlid), xmlid)
        for xmlid in ("g2p_pbms.menu_g2p_approval_queue", "pbms_analytics.menu_pbms_analytics", "base.menu_administration"):
            self.assertFalse(self._visible(u, xmlid), xmlid)
        with self.assertRaises(AccessError):
            self.finance.with_user(u).write({"name": "changed by manager"})
        program = self.env["g2p.program.definition"].with_user(u).create(self._new_program_vals("PBMS-PM-TEST"))
        self.assertTrue(program.exists())

    def test_program_manager_creates_cycles_and_lists(self):
        """Program -> enrolment cycle -> list and program -> disbursement cycle -> list, all as Program Manager."""
        u = self.manager
        program = self.env["g2p.program.definition"].with_user(u).create(self._new_program_vals("PBMS-PM-FLOW"))
        # Approval stages so creating a list also starts its workflow (set up by an administrator).
        stage_groups = {"ENROLMENT": "g2p_pbms.group_enrolment_1", "DISBURSEMENT": "g2p_pbms.group_disbursement_1"}
        for cycle_type, group in stage_groups.items():
            self.env["g2p.workflow.stage.definition"].create({
                "program_id": program.id, "cycle_type": cycle_type, "stage_number": 1,
                "stage_name": "Stage 1", "group_id": self.env.ref(group).id,
            })
        for opener, cycle_model in (("action_open_create_cycle_wizard", "g2p.enrollment.cycle"),
                                    ("action_open_create_disbursement_cycle_wizard", "g2p.disbursement.cycle")):
            action = getattr(program, opener)()
            Wizard = self.env[action["res_model"]].with_user(u).with_context(**action["context"])
            wizard = Wizard.create(Wizard.default_get(list(Wizard._fields)))
            wizard.action_confirm()
            cycle = self.env[cycle_model].with_user(u).search([("program_id", "=", program.id)])
            self.assertEqual(len(cycle), 1, cycle_model)
            list_action = cycle.action_create_new_list()
            List = self.env["g2p.beneficiary.list"].with_user(u).with_context(**list_action["context"])
            blist = List.create(List.default_get(list(List._fields)))
            self.assertEqual(blist.program_id, program)
            self.assertEqual(blist.workflow_approval_status, "PENDING", cycle_model)
            blist.action_save_and_open_summary()

    # ---- Finance officer ----
    def test_finance_officer_rights(self):
        u = self.finance
        self.assertTrue(self._has(u, "g2p_pbms.group_disbursement_approver"))
        self.assertTrue(self._visible(u, "g2p_pbms.menu_g2p_approval_queue"))
        for xmlid in ("base.group_system", "g2p_pbms.group_program_editor", "g2p_pbms.group_disbursement_editor"):
            self.assertFalse(self._has(u, xmlid), xmlid)
        self.assertFalse(self._visible(u, "pbms_analytics.menu_pbms_analytics"))

    # ---- Upgrade cleanup ----
    def test_resync_removes_stale_rights(self):
        approver = self.env.ref("g2p_pbms.group_disbursement_approver")
        system = self.env.ref("base.group_system")
        # As left by the old super-admin role: approver and Odoo admin rights on a Program Manager.
        for group in (approver, system):
            self.env.cr.execute(
                "INSERT INTO res_groups_users_rel (gid, uid) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (group.id, self.manager.id),
            )
        self.env.invalidate_all()
        self.assertTrue(self._has(self.manager, "g2p_pbms.group_disbursement_approver"))
        self.env["res.users"]._pbms_rbac_resync_roles()
        self.env.invalidate_all()
        self.assertFalse(self._has(self.manager, "g2p_pbms.group_disbursement_approver"))
        self.assertFalse(self._has(self.manager, "base.group_system"))
        # Finance officer keeps approval rights; the built-in admin keeps admin rights.
        self.assertTrue(self._has(self.finance, "g2p_pbms.group_disbursement_approver"))
        self.assertTrue(self._has(self.env.ref("base.user_admin"), "base.group_system"))

    # ---- In the browser ----
    def _cycles_url(self):
        return f"/web#action={self.env.ref('g2p_pbms.action_g2p_programs_enrolment_cycles').id}"

    def test_browser_system_admin(self):
        self.browser_js(self._cycles_url(), CHECK_PAGE % {"admin": "true", "create": "false"}, login="pbms_sysadmin", timeout=90)

    def test_browser_system_admin_other_lists(self):
        for xmlid in ("g2p_pbms.action_g2p_programs_disbursement_cycles", "g2p_pbms.action_g2p_programs_config"):
            action = self.env.ref(xmlid)
            self.browser_js(f"/web#action={action.id}", CHECK_PAGE_ANY % {"admin": "true"}, login="pbms_sysadmin", timeout=90)

    def test_browser_system_admin_program_form(self):
        program = self.env["g2p.program.definition"].search([], limit=1)
        if not program:
            program = self.env["g2p.program.definition"].create(self._new_program_vals("PBMS-SA-FORM"))
        url = f"/web#model=g2p.program.definition&id={program.id}&view_type=form"
        self.browser_js(url, CHECK_FORM, login="pbms_sysadmin", timeout=90)

    def test_browser_program_manager(self):
        self.browser_js(self._cycles_url(), CHECK_PAGE % {"admin": "false", "create": "null"}, login="pbms_manager", timeout=90)

    def _cycle_list_urls(self):
        return [f"/web#model={m}&view_type=list" for m in ("g2p.enrollment.cycle", "g2p.disbursement.cycle")]

    def test_browser_cycle_header_button_hidden_for_system_admin(self):
        for url in self._cycle_list_urls():
            self.browser_js(url, CHECK_CYCLE_HEADER % {"create": "false"}, login="pbms_sysadmin", timeout=90)

    def test_browser_cycle_header_button_shown_for_program_manager(self):
        for url in self._cycle_list_urls():
            self.browser_js(url, CHECK_CYCLE_HEADER % {"create": "true"}, login="pbms_manager", timeout=90)
