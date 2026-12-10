from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDisbursementCycleName(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Program = cls.env["g2p.program.definition"]
        registry = Program._fields["target_registry"].get_values(cls.env)[0]
        cls.program = Program.create({"program_mnemonic": "Cycle Name Test Programme", "target_registry": registry, "program_status": "ACTIVE"})

    def _create_with_wizard(self, name):
        wizard = self.env["g2p.disbursement.cycle.create.wizard"].create({
            "program_id": self.program.id,
            "cycle_name": name,
            "disbursement_schedule_date": "2026-12-20",
        })
        wizard.action_confirm()
        return self.env["g2p.disbursement.cycle"].search([("program_id", "=", self.program.id)], order="id desc", limit=1)

    def test_given_name_is_kept(self):
        cycle = self._create_with_wizard("December Payout")
        self.env.flush_all()
        cycle.invalidate_recordset()
        self.assertEqual(cycle.cycle_name, "December Payout")
        self.assertEqual(cycle.cycle_number, 1)

    def test_blank_name_falls_back_to_cycle_number(self):
        cycle = self.env["g2p.disbursement.cycle"].create({"program_id": self.program.id})
        self.assertEqual(cycle.cycle_name, "Cycle %s" % cycle.cycle_number)

    def test_second_cycle_keeps_its_own_name(self):
        self._create_with_wizard("November Payout")
        second = self._create_with_wizard("December Payout")
        self.assertEqual((second.cycle_number, second.cycle_name), (2, "December Payout"))
