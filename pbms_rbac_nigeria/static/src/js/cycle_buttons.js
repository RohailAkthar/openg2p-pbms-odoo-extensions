/** @odoo-module **/
import {ListController} from "@web/views/list/list_controller";
import {patch} from "@web/core/utils/patch";
import {onWillStart} from "@odoo/owl";

// Roles allowed to create cycles: the groups the create-cycle wizards' access rights require.
// Everyone else (System Administration, viewers, approvers) does not get the
// "Create New Cycle" buttons, instead of a button that ends in an access error.
const ENROLMENT_CYCLE_CREATORS = [
    "g2p_pbms.group_enrolment_operation",
    "g2p_pbms.group_program_administration",
    "g2p_pbms.group_program_super_administration",
];
const DISBURSEMENT_CYCLE_CREATORS = [
    "g2p_pbms.group_disbursement_operation",
    "g2p_pbms.group_program_administration",
    "g2p_pbms.group_program_super_administration",
];

async function hasAny(user, groups) {
    const results = await Promise.all(groups.map((g) => user.hasGroup(g)));
    return results.some(Boolean);
}

patch(ListController.prototype, {
    setup() {
        super.setup();
        // this.user and this.permissions come from g2p_pbms' ListController patch.
        this.permissions.canCreateEnrollmentCycle = false;
        this.permissions.canCreateDisbursementCycle = false;
        onWillStart(async () => {
            const model = this.props.resModel;
            if (model === "g2p.enrollment.cycle") {
                this.permissions.canCreateEnrollmentCycle = await hasAny(this.user, ENROLMENT_CYCLE_CREATORS);
            } else if (model === "g2p.disbursement.cycle") {
                this.permissions.canCreateDisbursementCycle = await hasAny(this.user, DISBURSEMENT_CYCLE_CREATORS);
            }
        });
    },
});
