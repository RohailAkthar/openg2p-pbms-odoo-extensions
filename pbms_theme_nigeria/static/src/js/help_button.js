/** @odoo-module **/
import {Component, onMounted, onWillUnmount, useState} from "@odoo/owl";
import {registry} from "@web/core/registry";
import {useBus, useService} from "@web/core/utils/hooks";

// ---------------------------------------------------------------------------------------------
// Help content, one entry per screen. The Help panel shows ONLY the entry for the screen the user
// is on (list page, popup, form, or a tab inside it). To add or change text, edit this object.
// Fields: title, intro, steps [], need, next, issues [], guide (Knowledge guide id), related [ids].
// ---------------------------------------------------------------------------------------------
const HELP = {
    // ---------------- Approvals
    "approvals": {
        title: "Approval Queue",
        intro: "Enrolment and disbursement lists waiting for your approval stage.",
        steps: [
            "Each row shows the program, cycle, type (enrolment or disbursement), current stage, list number and beneficiaries.",
            "Select View Details to open the list and review its statistics and beneficiaries.",
            "Approve moves the list to the next stage (or completes it at the last stage). Give a reason when asked.",
            "Reject needs a reason. The list is closed and the cycle can start a new version.",
        ],
        need: "Membership of the approval group for the list's current stage.",
        next: "Approved lists move on automatically. Check Approval History to see what you have actioned.",
        issues: [
            "An item is not in your queue: it is at a different stage.",
            "Approve fails: the required number of verifications is not complete.",
        ],
        guide: "use-approval-queue",
        related: ["verify-list", "approval-history"],
    },
    "approvals::approval history": {
        title: "Approval History",
        intro: "A permanent record of the approvals and rejections you have actioned.",
        steps: [
            "Entries are shown in time order.",
            "Each entry shows the program, cycle, stage, decision, user, time and reason.",
            "Use it to confirm who approved a list before payment.",
        ],
        need: "Access to the program.",
        next: "Go back to the Approval Queue for items still waiting for you.",
        issues: ["An entry is missing: that stage has not been actioned yet."],
        guide: "approval-history",
        related: ["use-approval-queue"],
    },

    // ---------------- Programs
    "programs": {
        title: "Programs",
        intro: "All programs, with their status and settings. Start here to create or open a program.",
        steps: [
            "Use the search box and Search to find a program by name.",
            "Select + New program to create one (see the help inside that popup).",
            "Open a program to check its target registry, frequencies, transfer types, rules and approval stages.",
            "Only Active programs should run new enrolment or disbursement cycles.",
        ],
        need: "Program Administration rights to create or change programs.",
        next: "After creating a program, add transfer types, eligibility rules, entitlement rules and approval stages.",
        issues: [
            "A program is missing from the list: check the search filters, or you may not have access to it.",
            "Cannot create: you need the Program Administration group.",
        ],
        guide: "create-program",
        related: ["setup-checklist", "configure-eligibility-rules", "configure-entitlement-rules", "configure-approval-workflow"],
    },
    "new program": {
        title: "How to create a program",
        intro: "Fill in the New program form to create the program. Rules and approvals are added after saving.",
        steps: [
            "Program Name: a short, unique mnemonic for the program.",
            "Description: what the program delivers and to whom.",
            "Program Status: Active, Paused or Closed. Only Active programs run new cycles.",
            "Target Registry: who the program serves (for example households or farmers). It cannot be changed safely once rules exist.",
            "Service Providers required: tick if benefits must be collected from named agencies or warehouses; leave it unticked to allow collection anywhere.",
            "Enrollment Frequency and Disbursement Frequency: Daily, Weekly, Fortnightly, Monthly, BiMonthly, Quarterly, SemiAnnually, Annually or OnDemand.",
            "Select Save program. Cancel closes the form without saving.",
        ],
        need: "The program design (target group, benefit, frequencies) and transfer types already created in Master Data.",
        next: "Open the saved program and add its transfer types, then eligibility rules, entitlement rules and approval stages.",
        issues: [
            "Cannot save: a required field is empty or the program name is already used.",
            "The target registry you need is not offered: ask the administrator to enable it.",
        ],
        guide: "create-program",
        related: ["setup-checklist", "create-benefit-code", "configure-eligibility-rules"],
    },
    "edit program": {
        title: "How to edit a program",
        intro: "Change the program's main settings in the Edit program form.",
        steps: [
            "Update the Program Name, Description or Program Status as needed. Set Paused or Closed to stop new cycles.",
            "Target Registry is read-only here: it cannot be changed safely once rules are written against it.",
            "Change Service Providers required, Enrollment Frequency or Disbursement Frequency if the program design changed.",
            "Select Save program to apply, or Cancel to discard your changes.",
        ],
        need: "Program Administration rights.",
        next: "Confirm the saved values in the Programs list before starting the next cycle.",
        issues: [
            "Cannot save: a required field is empty or the program name is already used.",
            "Fields are read-only: you do not have edit rights for this program.",
        ],
        guide: "create-program",
        related: ["configure-eligibility-rules", "configure-entitlement-rules", "configure-approval-workflow"],
    },
    "program": {
        title: "Program details",
        intro: "The program's settings. Use the tabs to configure what the program delivers, who is eligible, how much they get and who approves.",
        steps: [
            "Check the program name, status, target registry and frequencies at the top.",
            "Program Benefit Codes: the transfer types this program delivers.",
            "Eligibility Rules / Entitlement Rules: who is eligible and how much each beneficiary receives.",
            "Enrolment Workflow / Disbursement Workflow: approval stages and verification requirements.",
            "Save authorised changes and confirm the displayed values before starting a cycle.",
        ],
        need: "Program Administration rights to change settings.",
        next: "When rules and approval stages are in place, set the program Active and create the first enrolment cycle.",
        issues: ["A cycle cannot start: check the program has transfer types, at least one rule and approval stages for that cycle type."],
        guide: "create-program",
        related: ["configure-eligibility-rules", "configure-entitlement-rules", "configure-approval-workflow"],
    },
    "program::program benefit codes": {
        title: "Program transfer types",
        intro: "The transfer types (benefits) this program delivers.",
        steps: [
            "Add a line for each transfer type the program delivers.",
            "Only transfer types already created in Master Data > Transfer Types can be selected.",
            "Save the program. Entitlement rules and sponsor banks use these program transfer types.",
        ],
        need: "Transfer types created in Master Data.",
        next: "Define the eligibility rules.",
        issues: ["A transfer type is not offered: create it first in Master Data > Transfer Types."],
        guide: "create-program",
        related: ["create-benefit-code", "create-sponsor-bank"],
    },
    "program::eligibility rules": {
        title: "Eligibility rules",
        intro: "Eligibility rules decide which registry records enter an enrolment list.",
        steps: [
            "Add a rule and give it a mnemonic, description and rule number. Rules run in rule-number order.",
            "Build the domain from fields of the target registry, for example household size > 4 and state = Kano.",
            "Set the operator: NONE for the first rule, then UNION to add people, INTERSECT to keep only those matching both, EXCEPT to remove people.",
            "Save. PBMS generates the query from your domain.",
        ],
        need: "Written eligibility criteria and the registry fields they depend on.",
        next: "Define the entitlement rules.",
        issues: [
            "Empty list after processing: rules too strict, or INTERSECT / EXCEPT used where UNION was intended.",
            "A field is not offered: it does not exist on the target registry.",
        ],
        guide: "configure-eligibility-rules",
        related: ["configure-entitlement-rules", "create-enrolment-list"],
    },
    "program::entitlement rules": {
        title: "Entitlement rules",
        intro: "Entitlement rules decide how much each eligible beneficiary receives.",
        steps: [
            "Add a rule and choose the transfer type. Decimal places and unit come from the transfer type.",
            "Set the quantity: the base amount per beneficiary.",
            "Optionally set a multiplier from a registry field, for example number of children.",
            "Build the domain for which beneficiaries the rule applies to, then save.",
        ],
        need: "Approved benefit amounts and the program's transfer types.",
        next: "Configure the approval stages.",
        issues: [
            "A beneficiary receives nothing: no entitlement rule matches them.",
            "An amount looks wrong: check quantity, multiplier and decimal places.",
        ],
        guide: "configure-entitlement-rules",
        related: ["configure-approval-workflow", "create-disbursement-list"],
    },
    "program::workflow": {
        title: "Approval stages and verification",
        intro: "Who must approve each list, in what order, and how many verifications are needed first.",
        steps: [
            "Add stages with a number, a name and an Approval Group. Only members of that group can approve the stage.",
            "Stage numbers and names must be unique. A list moves from stage 1 to the last stage.",
            "Set the minimum verifications required before a list may be approved.",
            "Auto approve: if verifications required is 0 and Auto approve is ticked, lists are approved as soon as they are created.",
        ],
        need: "The agreed approval chain and the groups for each stage.",
        next: "The program is ready. Create the first enrolment cycle.",
        issues: [
            "A list is stuck: nobody holds the group of the current stage.",
            "The Approve button is missing: you are not in the stage's group.",
        ],
        guide: "configure-approval-workflow",
        related: ["use-approval-queue", "verify-list"],
    },
    "program::cycles": {
        title: "Program cycles",
        intro: "The enrolment or disbursement cycles that belong to this program.",
        steps: [
            "Each row shows a cycle with its number, stage and status.",
            "Open a cycle to see its lists, statistics and approval history.",
            "New cycles are created from the Enrolment Cycles or Disbursement Cycles menu.",
        ],
        need: "Access to the program.",
        next: "Open the latest cycle to continue its work.",
        issues: ["No cycles shown: the program has not run a cycle yet."],
        guide: "end-to-end-workflow",
        related: ["enrolment-overview", "disbursement-overview"],
    },

    // ---------------- Enrolment
    "enrolment cycles": {
        title: "Enrolment Cycles",
        intro: "Programs with their current enrolment cycle, version, stage and status.",
        steps: [
            "Find the program and check its current cycle and status.",
            "Create New Cycle on the program row starts a new enrolment round.",
            "View opens the program's cycles. Inside a cycle, Create New List builds the beneficiary list.",
            "The list then goes through verification and approval.",
        ],
        need: "An Active program with eligibility rules, and the Enrolment Operation group.",
        next: "Open the cycle and create the enrolment list.",
        issues: [
            "Create New Cycle is unavailable: an earlier cycle is not finished, the program is not Active, or you lack the role.",
            "Only one work-in-progress list is allowed per cycle.",
        ],
        guide: "enrolment-overview",
        related: ["create-enrolment-cycle", "create-enrolment-list", "verify-list"],
    },
    "new enrolment cycle": {
        title: "How to create an enrolment cycle",
        intro: "The New Enrolment Cycle form starts one enrolment round for the program.",
        steps: [
            "Program: filled in from the row you selected. Check it is the right program.",
            "Cycle Name: give the cycle a clear name, for example the month or round.",
            "Cycle Number and Creation Date are assigned automatically.",
            "Select Create. Then use View on the program to open its cycles.",
        ],
        need: "The program is Active, and its previous cycle is complete (unless on-demand cycles are allowed).",
        next: "Open the new cycle and select Create New List.",
        issues: ["Create is refused: an earlier cycle is not finished or the program is not Active."],
        guide: "create-enrolment-cycle",
        related: ["create-enrolment-list", "enrolment-overview"],
    },
    "enrolment cycles::program": {
        title: "Program enrolment cycles",
        intro: "All enrolment cycles of this program.",
        steps: [
            "Each row is one cycle with its number, version, stage and status.",
            "Select View on a cycle to open its detail screen.",
            "In the cycle, use Create New List to build the beneficiary list.",
        ],
        need: "Enrolment Operation, Verification or Approval rights.",
        next: "Open the latest cycle to continue.",
        issues: ["Create New List disabled: a list is already in progress for this cycle."],
        guide: "create-enrolment-list",
        related: ["enrolment-overview", "verify-list"],
    },

    // ---------------- Disbursement
    "disbursement cycles": {
        title: "Disbursement Cycles",
        intro: "Programs with their current payment cycle and approval state.",
        steps: [
            "Find the program and check its current cycle and status.",
            "Create New Cycle starts a payment round. Its number and date follow the program settings.",
            "View opens the program's cycles. Inside a cycle, Create New List calculates entitlements.",
            "Verify and approve the list. Final approval creates the payment envelope and batches.",
        ],
        need: "An approved enrolment, entitlement rules and the Disbursement Operation group.",
        next: "Open the cycle and create the disbursement list.",
        issues: ["Create New Cycle not allowed: the previous cycle is unfinished, or on-demand cycles are not enabled."],
        guide: "disbursement-overview",
        related: ["create-disbursement-cycle", "create-disbursement-list", "track-payments"],
    },
    "new disbursement cycle": {
        title: "How to create a disbursement cycle",
        intro: "The New Disbursement Cycle form starts one payment round for the program.",
        steps: [
            "Program: filled in from the row you selected. Check it is the right program.",
            "Check the cycle name, number and scheduled date. They follow the program's disbursement frequency.",
            "Select Create. Then use View on the program to open its cycles.",
        ],
        need: "The program is Active, with entitlement rules and an approved enrolment.",
        next: "Open the new cycle and select Create New List.",
        issues: ["Create is refused: the previous cycle is unfinished, or on-demand cycles are not enabled."],
        guide: "create-disbursement-cycle",
        related: ["create-disbursement-list", "disbursement-overview"],
    },
    "disbursement cycles::program": {
        title: "Program disbursement cycles",
        intro: "All disbursement cycles of this program.",
        steps: [
            "Each row is one cycle with its number, scheduled date, stage and status.",
            "Select View on a cycle to open its detail screen.",
            "In the cycle, use Create New List to calculate entitlements.",
        ],
        need: "Disbursement Operation, Verification or Approval rights.",
        next: "Open the latest cycle to continue.",
        issues: ["Create New List disabled: a list is already in progress for this cycle."],
        guide: "create-disbursement-list",
        related: ["disbursement-overview", "track-payments"],
    },

    // ---------------- Cycle detail (shared by enrolment and disbursement)
    "cycle detail": {
        title: "Cycle detail",
        intro: "One cycle: its list, workflow state, statistics, beneficiaries and approval history.",
        steps: [
            "Check the Cycle, Workflow and Beneficiaries cards at the top.",
            "Create New List is available when the cycle can take a new version. Wait for processing to reach complete.",
            "Use the tabs to review statistics, beneficiaries and history.",
            "Approve / Reject appears when the list is at your stage.",
        ],
        need: "The right operation, verification or approval group for this cycle.",
        next: "When processing is complete, verify the list and send it to approval.",
        issues: [
            "Status failed: note the error code, fix the rule or data, and create a new list.",
            "Numbers not updating: refresh. Background tasks update asynchronously.",
        ],
        guide: "create-enrolment-list",
        related: ["verify-list", "use-approval-queue", "status-glossary"],
    },
    "cycle detail::statistics": {
        title: "Cycle statistics",
        intro: "Counts and results from processing this list.",
        steps: [
            "Check eligibility (and, for disbursement, entitlement) status: pending, processing, complete or failed.",
            "Review the beneficiary count and rule results.",
            "For disbursement, check total quantity per transfer type against available funds.",
        ],
        need: "The list has been created.",
        next: "Review the Beneficiaries tab, then verify the list.",
        issues: ["Stuck on pending or processing: refresh, then contact the administrator if it does not move."],
        guide: "status-glossary",
        related: ["create-enrolment-list", "create-disbursement-list"],
    },
    "cycle detail::beneficiaries": {
        title: "Cycle beneficiaries",
        intro: "The people on this list.",
        steps: [
            "Check a sample of beneficiaries against the program's eligibility criteria.",
            "For disbursement lists, check each beneficiary's entitlement amount.",
            "Record a verification when you are satisfied.",
        ],
        need: "Processing is complete.",
        next: "Verify the list and send it to approval.",
        issues: ["Someone expected is missing: check the eligibility rules and the registry data."],
        guide: "verify-list",
        related: ["configure-eligibility-rules", "configure-entitlement-rules"],
    },
    "cycle detail::approval history": {
        title: "Cycle approval history",
        intro: "Every approval and rejection on this list.",
        steps: ["Entries are in time order.", "Each entry shows stage, decision, user, time and reason."],
        need: "Access to the program.",
        next: "Use it to confirm who approved before payment.",
        issues: ["Entry missing: that stage has not been actioned yet."],
        guide: "approval-history",
        related: ["use-approval-queue"],
    },
    "cycle detail::previous versions": {
        title: "Previous list versions",
        intro: "Earlier lists for this cycle, for example ones that were rejected.",
        steps: ["Open a previous version to compare it with the current list.", "Only the current version can be approved."],
        need: "Access to the program.",
        next: "Continue with the current list.",
        issues: [],
        guide: "create-enrolment-list",
        related: ["approval-history"],
    },
    "cycle detail::disbursement rules": {
        title: "Disbursement rules",
        intro: "The priority and entitlement rules applied to this disbursement list.",
        steps: [
            "A priority rule orders or restricts beneficiaries for this cycle, for example when funds are limited.",
            "Entitlement rules from the program set how much each beneficiary receives.",
        ],
        need: "Entitlement rules on the program.",
        next: "Review the statistics and beneficiaries, then verify.",
        issues: ["Totals exceed available funds: tighten the priority rule or revise the rule quantity."],
        guide: "create-disbursement-list",
        related: ["configure-entitlement-rules"],
    },
    "cycle detail::payments": {
        title: "Payment envelopes and batches",
        intro: "After final approval PBMS creates an envelope and batches and reports funding, dispatch and reconciliation.",
        steps: [
            "Envelope: disbursements declared against received, funds available and blocked, attempts and the latest error.",
            "Batches: disbursements shipped, reconciled and reversed.",
            "Select View Payments to see payment status per beneficiary.",
        ],
        need: "An approved disbursement list.",
        next: "Confirm settlement separately from dispatch before closing the cycle.",
        issues: [
            "Funds not available or blocked: check the sponsor bank and its link to the program transfer type.",
            "Still failing after retries: send the record reference and error code to the PBMS administrator.",
        ],
        guide: "track-payments",
        related: ["create-sponsor-bank", "status-glossary"],
    },
    "payments": {
        title: "Payment status",
        intro: "The payment status of each beneficiary in a disbursement envelope.",
        steps: [
            "Check each payment's status as returned by the bank.",
            "Use search and filters to find failed or pending payments.",
            "Confirm the settlement state separately from dispatch.",
        ],
        need: "An approved disbursement list with its envelope created.",
        next: "Report failed payments with the record reference to the PBMS administrator.",
        issues: ["Status not updating: background processing may still be running. Refresh later."],
        guide: "track-payments",
        related: ["status-glossary", "troubleshooting"],
    },

    // ---------------- Master data
    "master data": {
        title: "Master data",
        intro: "Reference data used across programs: sponsor banks and transfer types.",
        steps: [
            "Pick Sponsor Banks or Transfer Types from the menu.",
            "Create transfer types first, then sponsor banks, before using them in a program.",
        ],
        need: "Master data editor rights.",
        next: "Create or open a program and add its transfer types.",
        issues: [],
        guide: "setup-checklist",
        related: ["create-benefit-code", "create-sponsor-bank"],
    },
    "transfer types": {
        title: "Transfer types",
        intro: "The benefits programs can deliver, such as a digital cash transfer or a food commodity.",
        steps: [
            "Use the search box to find a transfer type.",
            "Select + Create transfer type to add one (see the help inside that popup).",
            "Click a row to view it, and use Edit to change it.",
            "Transfer types must exist before they can be added to a program.",
        ],
        need: "Transfer type editor rights.",
        next: "Add the transfer type to a program and link it to a sponsor bank.",
        issues: ["A transfer type is not offered in a program: confirm it was saved here."],
        guide: "create-benefit-code",
        related: ["create-sponsor-bank", "create-program"],
    },
    "new transfer type": {
        title: "How to create a transfer type",
        intro: "Fill in the form to create a transfer type that programs can deliver.",
        steps: [
            "Mnemonic: a short unique code, for example CASH-MONTHLY.",
            "Benefit type: Cash (Digital), Cash (Physical), Commodity, Service or Combination.",
            "Measurement unit: the currency for cash (for example NGN), or the unit for commodities (for example kg).",
            "Decimal places: how many decimals are allowed in quantities.",
            "Add a description and save.",
        ],
        need: "Transfer type editor rights.",
        next: "Create a sponsor bank, then add the transfer type to a program.",
        issues: ["Cannot save: cash types need a measurement unit."],
        guide: "create-benefit-code",
        related: ["create-sponsor-bank", "create-program"],
    },
    "edit transfer type": {
        title: "How to edit a transfer type",
        intro: "Change the settings of an existing transfer type.",
        steps: [
            "Update the benefit type, measurement unit, decimal places or description.",
            "Cash types must keep a measurement unit (currency).",
            "Save. The change applies to every program that uses this transfer type.",
        ],
        need: "Transfer type editor rights.",
        next: "Check programs and entitlement rules that use this transfer type still look right.",
        issues: ["Cannot save: cash types need a measurement unit."],
        guide: "create-benefit-code",
        related: ["configure-entitlement-rules"],
    },
    "transfer type": {
        title: "Transfer type details",
        intro: "The settings of one transfer type.",
        steps: [
            "Check the mnemonic, benefit type, measurement unit and decimal places.",
            "Use Edit to change it. Changes apply to programs that use it.",
        ],
        need: "Transfer type editor rights to make changes.",
        next: "Close to return to the list.",
        issues: [],
        guide: "create-benefit-code",
        related: ["create-program"],
    },
    "sponsor banks": {
        title: "Sponsor banks",
        intro: "The banks that hold the funds for disbursement.",
        steps: [
            "Use the search box to find a bank.",
            "Select + Create sponsor bank to add one (see the help inside that popup).",
            "Use Edit to change a bank, its administrator or the transfer types it serves.",
            "Check each bank is linked to the correct program transfer types before disbursing.",
        ],
        need: "Service provider / warehouse editor rights.",
        next: "Confirm the bank is linked to the program's transfer types.",
        issues: ["Funds reported unavailable later: check the bank is linked to the correct program transfer type."],
        guide: "create-sponsor-bank",
        related: ["create-benefit-code", "track-payments"],
    },
    "edit sponsor bank": {
        title: "How to edit a sponsor bank",
        intro: "Change a sponsor bank's details, its administrator, or the transfer types it serves.",
        steps: [
            "Update the bank details or the administrator's name, email and mobile.",
            "Add or remove the program transfer types the bank serves.",
            "Save, and check the bank is still linked to the right programs before the next disbursement.",
        ],
        need: "Service provider / warehouse editor rights.",
        next: "Confirm the program transfer types linked to the bank.",
        issues: ["Funds reported unavailable later: check the bank is linked to the correct program transfer type."],
        guide: "create-sponsor-bank",
        related: ["track-payments"],
    },
    "new sponsor bank": {
        title: "How to create a sponsor bank",
        intro: "Fill in the form to register a bank that funds disbursements.",
        steps: [
            "Enter the bank name and mnemonic.",
            "Add the administrator details: name, email and mobile of the bank contact.",
            "Add the program transfer types the bank serves.",
            "Save, and check the bank is tied to the right program before disbursing.",
        ],
        need: "Bank name, administrator contact, and the program transfer types it will fund.",
        next: "Open the program and confirm its transfer types.",
        issues: ["A program transfer type is not offered: add the transfer type to the program first."],
        guide: "create-sponsor-bank",
        related: ["create-benefit-code", "track-payments"],
    },

    // ---------------- Analytics
    "analytics": {
        title: "Analytics",
        intro: "A dashboard of disbursement and payment figures across programs.",
        steps: [
            "Disbursement Trends: amount disbursed per month.",
            "Payment Outcome: how many payments were reconciled, are in progress or were reversed.",
            "Beneficiaries by Programme: beneficiary numbers for each program.",
            "Payment Pipeline: received by G2P Bridge, shipped to the sponsor bank, reconciled (paid) and reversed by the bank.",
            "Batch Processing: how many batches succeeded, are pending or failed.",
        ],
        need: "Access to the programs whose figures you want to see.",
        next: "Open the Disbursement Cycles screen to act on a cycle with failed or reversed payments.",
        issues: [
            "Figures look out of date: refresh the page. Payment status is updated by background jobs.",
            "A program is missing: it has no approved disbursement yet, or you do not have access to it.",
        ],
        guide: "track-payments",
        related: ["disbursement-overview", "status-glossary"],
    },

    // ---------------- Registries
    "farmer registry": {
        title: "Farmer Registry",
        intro: "The farmer records programs can target.",
        steps: [
            "Use the search box to find a farmer.",
            "Open a record to see its details.",
            "Programs with this target registry build their eligibility rules on these fields.",
        ],
        need: "Access to the registry.",
        next: "Use these fields when writing a program's eligibility rules.",
        issues: ["A record is missing: check the search filters, or it has not been synced into PBMS yet."],
        guide: "configure-eligibility-rules",
        related: ["create-program"],
    },
    "student registry": {
        title: "Student Registry",
        intro: "The student records programs can target.",
        steps: [
            "Use the search box to find a student.",
            "Open a record to see its details.",
            "Programs with this target registry build their eligibility rules on these fields.",
        ],
        need: "Access to the registry.",
        next: "Use these fields when writing a program's eligibility rules.",
        issues: ["A record is missing: check the search filters, or it has not been synced into PBMS yet."],
        guide: "configure-eligibility-rules",
        related: ["create-program"],
    },

    // ---------------- Administration (System Administration role only)
    "user access settings": {
        title: "User access settings",
        intro: "Manage who can sign in to PBMS and what each person can do.",
        steps: [
            "Use the search box to find a user by name or email.",
            "Select + New user to add someone (see the help inside that popup).",
            "Open a user to change their roles on the Access Rights tab.",
            "Refresh reloads the list.",
        ],
        need: "The System Administration role.",
        next: "After creating a user, open them and assign their PBMS roles.",
        issues: [
            "A user cannot see a menu or button: they are missing the role for it. Open the user and add it.",
            "A user cannot sign in: check the account is active and the email / username is correct.",
        ],
        guide: "roles-and-permissions",
        related: ["sign-in", "configure-approval-workflow"],
    },
    "new user": {
        title: "How to create a user",
        intro: "Fill in the New user form to give a staff member a PBMS account.",
        steps: [
            "Name: the person's full name.",
            "Email: used to sign in. It must be unique.",
            "Administration: tick only for people who manage users and settings (System Administration).",
            "Choose the PBMS role the person needs (for example Program Manager, an operation, verification or approval role).",
            "Save. Discard closes the form without creating the user.",
        ],
        need: "The System Administration role, and the person's name, email and job role.",
        next: "Open the new user to check the Access Rights tab, then share the sign-in details with them.",
        issues: [
            "Cannot save: the email is already used by another user.",
            "The user signs in but sees too few menus: add the missing role on the Access Rights tab.",
        ],
        guide: "roles-and-permissions",
        related: ["sign-in"],
    },
    "user": {
        title: "User access rights",
        intro: "The roles assigned to this user. Roles decide which menus appear and which actions the user can take.",
        steps: [
            "OpenG2P PBMS: choose the user's PBMS role. System Administration runs the ADMINISTRATION pages, Program Manager creates programs and cycles, Finance officer approves disbursement lists (Disbursement Stage 1).",
            "Operation, verification and approval roles let the user create, verify or approve enrolment and disbursement lists.",
            "OpenG2P Documents Module: access to the document store.",
            "Save. The user sees the change the next time they load a page.",
        ],
        need: "The System Administration role.",
        next: "Ask the user to refresh PBMS and confirm they can see what they need.",
        issues: [
            "Approve / Reject missing for an approver: the user is not in the group set for that approval stage on the program.",
            "Too much access: remove roles the person does not need for their job.",
        ],
        guide: "roles-and-permissions",
        related: ["configure-approval-workflow", "use-approval-queue"],
    },
    "developer apps": {
        title: "Developer apps",
        intro: "Install, upgrade and manage the modules of this PBMS instance. For technical administrators only.",
        steps: [
            "Use the search box to find a module.",
            "Update apps list scans the server for new or changed modules.",
            "Open a module card to install, upgrade or uninstall it.",
            "Upgrade a module after its code has been updated on the server.",
        ],
        need: "The System Administration role and a planned change. Do this outside working hours where possible.",
        next: "After installing or upgrading, refresh the browser and check the affected screens.",
        issues: [
            "Uninstalling a module deletes its data. Never uninstall a PBMS module on a live system.",
            "A module is not listed: select Update apps list first.",
            "Upgrade fails: note the error and send it to the technical team.",
        ],
        guide: "troubleshooting",
        related: [],
    },
    "update apps list": {
        title: "Update apps list",
        intro: "Scans the server for new or changed modules so they appear in Developer apps.",
        steps: ["Select Update to scan.", "Close the popup. The module cards reload automatically."],
        need: "The System Administration role.",
        next: "Find the module and install or upgrade it.",
        issues: ["A new module still does not appear: check it is in the server's addons path, then update again."],
        guide: "troubleshooting",
        related: [],
    },
    "general settings": {
        title: "General settings (G2P PBMS Settings)",
        intro: "System-wide connection settings for PBMS. Wrong values stop PBMS talking to other systems, so change them only when instructed.",
        steps: [
            "G2P PBMS Settings: the Staff Portal API URL (base address only, no path).",
            "G2P Bridge Settings: the Bridge Partner API URL used to send disbursements for payment.",
            "G2P Document Store Settings: the default document store for new documents.",
            "Keymanager Configuration: turn signing on or off and set its base URL, timeout, application ID and reference ID.",
            "Keycloak Configuration: authentication used when talking to the Keymanager (URL, client ID, secret, grant type).",
            "Select Save to apply, or Discard to undo your changes.",
        ],
        need: "The System Administration role and the correct values from the technical team.",
        next: "After saving, test the affected step (for example a disbursement or a document upload).",
        issues: [
            "URLs must be the base address only, for example https://host:8000, with no path.",
            "Payments stop being sent after a change: check the Bridge Partner API URL.",
            "Keep the Keycloak client secret confidential. Do not share screenshots of this page.",
        ],
        guide: "troubleshooting",
        related: [],
    },
};

const GENERIC = {
    title: "This screen",
    intro: "Review the records shown and use the search box to find what you need.",
    steps: [
        "Confirm you are on the right program or record.",
        "Use the search box and the Search button to narrow the list.",
        "Open a record to see its details before taking any action.",
    ],
    need: "An authorised PBMS staff account. Available actions depend on your assigned permissions.",
    next: "Confirm the status or saved values shown by PBMS before continuing.",
    issues: ["If access is denied or processing fails, contact the PBMS administrator with the record reference and error message."],
    guide: "what-is-pbms",
    related: ["troubleshooting"],
};

// Aliases: other names that show the same help.
HELP["program management"] = HELP["programs"];
HELP["approval queue"] = HELP["approvals"];
HELP["enrollment cycles"] = HELP["enrolment cycles"];
HELP["benefit codes"] = HELP["transfer types"];
HELP["program configuration"] = HELP["programs"];
HELP["user access"] = HELP["user access settings"];
HELP["users"] = HELP["user access settings"];
HELP["apps"] = HELP["developer apps"];
HELP["settings"] = HELP["general settings"];
HELP["user::access rights"] = HELP["user"];

// Titles of the Knowledge guides used for the links in the panel (ids from pbms_knowledge guides_data.js).
const GUIDE_TITLES = {
    "what-is-pbms": "What is PBMS and how does it work",
    "sign-in": "Signing in, signing out and account access",
    "roles-and-permissions": "Roles and what each can do",
    "setup-checklist": "Program setup checklist",
    "create-benefit-code": "Create a transfer type",
    "create-sponsor-bank": "Create a sponsor bank",
    "create-program": "Create and configure a program",
    "configure-eligibility-rules": "Configure eligibility rules",
    "configure-entitlement-rules": "Configure entitlement rules",
    "configure-approval-workflow": "Configure approval stages and verification",
    "enrolment-overview": "Enrolment workflow overview",
    "create-enrolment-cycle": "Create an enrolment cycle",
    "create-enrolment-list": "Create an enrolment list",
    "verify-list": "Verify a beneficiary list",
    "disbursement-overview": "Disbursement workflow overview",
    "create-disbursement-cycle": "Create a disbursement cycle",
    "create-disbursement-list": "Create a disbursement list",
    "track-payments": "Track payments and fix failures",
    "use-approval-queue": "Review and approve lists in the queue",
    "approval-history": "Read approval history",
    "end-to-end-workflow": "End-to-end workflow at a glance",
    "status-glossary": "Statuses and what they mean",
    "troubleshooting": "Troubleshooting",
};

// Optional link for "Ask local AI about this stage"; the link is hidden while this is empty.
const AI_HELP_URL = "";

// Which Knowledge guide the (i) icon next to a page title opens. Keys are lower-case page titles.
const GUIDE_FOR = {
    "approvals": "use-approval-queue",
    "approval queue": "use-approval-queue",
    "approval history": "approval-history",
    "programs": "create-program",
    "program management": "create-program",
    "enrolment cycles": "enrolment-overview",
    "enrollment cycles": "enrolment-overview",
    "enrollment cycle": "enrolment-overview",
    "enrolment cycle": "enrolment-overview",
    "disbursement cycles": "disbursement-overview",
    "disbursement cycle": "disbursement-overview",
    "transfer types": "create-benefit-code",
    "sponsor banks": "create-sponsor-bank",
    "master data": "setup-checklist",
    "cycle detail": "end-to-end-workflow",
    "user access settings": "roles-and-permissions",
    "developer apps": "troubleshooting",
    "analytics": "track-payments",
};
const DEFAULT_GUIDE = "what-is-pbms";

// Controller we came from when the Knowledge library was opened from Help / an (i) icon.
let returnTo = null;

function textOf(el) {
    return ((el && el.textContent) || "").replace(/\s+/g, " ").trim().toLowerCase();
}

class NsipaHelp extends Component {
    static template = "pbms_theme_nigeria.NsipaHelp";
    static props = {};

    setup() {
        this.menus = useService("menu");
        this.router = useService("router");
        this.action = useService("action");
        this.notification = useService("notification");
        this.state = useState({open: false, help: GENERIC, name: ""});
        // Re-render when the screen changes so the button can switch between Help and Back,
        // and so an open panel follows the user to the new screen.
        useBus(this.env.bus, "ACTION_MANAGER:UI-UPDATED", () => {
            if (this.state.open) {
                setTimeout(() => this._refresh(), 50);
            }
            this.render();
        });
        this._onDocClick = (ev) => {
            // An open panel follows what the click changed: a tab, a popup closing (Save / Cancel), etc.
            // Odoo sends no event when a popup closes, so re-check shortly after any click outside the panel.
            if (this.state.open && !(ev.target.closest && ev.target.closest(".nsipa_help"))) {
                setTimeout(() => this.state.open && this._refresh(), 300);
            }
            this._onInfoClick(ev);
        };
        onMounted(() => document.addEventListener("click", this._onDocClick));
        onWillUnmount(() => document.removeEventListener("click", this._onDocClick));
    }

    // The (i) icon next to every page title opens the matching Knowledge guide.
    _onInfoClick(ev) {
        // The (i) in a popup title ("New program" etc.) is drawn by CSS (::after), so it is not a real
        // element: a click on the title bar counts as a click on the icon when it lands just right of the
        // title text, where the icon is drawn (14px gap, 24px wide).
        const modalTitle = ev.target.closest && ev.target.closest(".modal-header .modal-title");
        if (modalTitle) {
            const content = modalTitle.closest(".modal-content");
            if (content && content.querySelector(".nsipa_prog_popup")) {
                const range = document.createRange();
                range.selectNodeContents(modalTitle);
                const text = range.getBoundingClientRect();
                const box = modalTitle.getBoundingClientRect();
                const onIcon =
                    ev.clientX >= text.right &&
                    ev.clientX <= text.right + 14 + 24 + 8 &&
                    ev.clientY >= box.top &&
                    ev.clientY <= box.bottom;
                if (onIcon) {
                    const help = HELP[this._popupKey(textOf(modalTitle))];
                    this.openKnowledge((help && help.guide) || GUIDE_FOR[this._menuName()] || DEFAULT_GUIDE);
                }
            }
            return;
        }
        const icon = ev.target.closest && ev.target.closest(".nsipa_info_icon");
        if (!icon) {
            return;
        }
        const h1 = icon.closest("h1");
        const title = textOf(h1).replace(/\bi\s*$/, "").trim();
        this.openKnowledge(GUIDE_FOR[title] || this._currentHelp().guide || DEFAULT_GUIDE);
    }

    // Opens the Knowledge library (module pbms_knowledge) at a guide. Falls back to the
    // in-page help panel when that module is not installed.
    openKnowledge(guide) {
        if (registry.category("actions").contains("pbms_knowledge")) {
            this.state.open = false;
            const current = this.action.currentController;
            if (current && !(current.action && current.action.tag === "pbms_knowledge")) {
                returnTo = current.jsId;
            }
            this.action.doAction({
                type: "ir.actions.client",
                tag: "pbms_knowledge",
                name: "Knowledge",
                params: {guide: guide || DEFAULT_GUIDE},
            });
        } else {
            // Knowledge module not loaded (not installed / assets not rebuilt): say so instead of doing nothing.
            if (this.state.open) {
                this.notification.add(
                    "The Knowledge library is not available on this server. Ask your administrator to install or upgrade the 'PBMS Knowledge Management' (pbms_knowledge) module.",
                    {type: "warning"}
                );
            }
            this.state.open = true;
        }
    }

    get inKnowledge() {
        const c = this.action.currentController;
        return !!(c && c.action && c.action.tag === "pbms_knowledge");
    }

    // Back from the Knowledge library to the screen the user came from.
    async goBack() {
        if (returnTo) {
            try {
                await this.action.restore(returnTo);
                returnTo = null;
                return;
            } catch {
                returnTo = null;
            }
        }
        window.history.back();
    }

    openCurrentGuide() {
        this.openKnowledge(this.state.help.guide || DEFAULT_GUIDE);
    }

    // ------------------------------------------------------------------ screen detection

    // Name of the menu for the open screen. The menu whose action is open wins: the ADMINISTRATION
    // pages keep the PBMS root menu in the URL, so the URL's menu alone would just say "PBMS".
    _menuName() {
        const c = this.action.currentController;
        const actionId = c && c.action && c.action.id;
        if (actionId) {
            const menu = this.menus.getAll().find((m) => m.actionID === actionId);
            if (menu) {
                return textOf({textContent: menu.name});
            }
        }
        const hash = this.router.current.hash || {};
        const menu = hash.menu_id ? this.menus.getMenu(hash.menu_id) : null;
        return textOf({textContent: (menu && menu.name) || ""});
    }

    // Help key for a popup, from its title ("New program", "New Transfer Type", ...).
    _popupKey(title) {
        if (title.includes("enrolment cycle") || title.includes("enrollment cycle")) {
            return "new enrolment cycle";
        }
        if (title.includes("disbursement cycle")) {
            return "new disbursement cycle";
        }
        if (title.includes("user")) {
            return title.includes("new") || title.includes("create") ? "new user" : "user";
        }
        if (title.includes("module") || title.includes("apps list")) {
            return "update apps list";
        }
        const mode = title.includes("edit") ? "edit " : title.includes("new") || title.includes("create") ? "new " : "";
        if (title.includes("transfer type") || title.includes("benefit code")) {
            return `${mode}transfer type`;
        }
        if (title.includes("sponsor bank")) {
            return `${mode || "edit "}sponsor bank`;
        }
        if (title.includes("program")) {
            return mode ? `${mode}program` : "program";
        }
        return "";
    }

    // Text of the active tab inside `root` (notebook pages, Approval Queue / History).
    _activeTab(root) {
        return textOf(root && root.querySelector(".nav-tabs .nav-link.active"));
    }

    // Picks the most specific help for what is on screen right now:
    // 1. an open popup, 2. a tab inside the current page, 3. a full-page form, 4. the menu.
    _currentHelp() {
        // 1. Popup on top of the page.
        const dialogs = document.querySelectorAll(".o_dialog .modal-content");
        const dialog = dialogs[dialogs.length - 1];
        if (dialog) {
            const key = this._popupKey(textOf(dialog.querySelector(".modal-title")));
            if (HELP[key]) {
                return HELP[key];
            }
        }

        const urlHash = this.router.current.hash || {};
        const c = this.action.currentController;
        const act = (c && c.action) || {};
        // What is open, read from the action manager (the URL can lag behind a click).
        const hash = {
            model: act.res_model || urlHash.model,
            view_type: (c && c.view && c.view.type) || urlHash.view_type,
            id: (c && c.props && c.props.resId) || urlHash.id,
            action: act.tag || urlHash.action,
        };
        const menu = this._menuName();
        const page = document.querySelector(".o_action_manager > .o_action:last-child") || document;
        const tab = this._activeTab(page);
        let base = menu;

        // 2/3. Full-page forms and client actions that are not their menu's main list.
        if (hash.action === "g2p_approvals_tabbed") {
            base = "approvals";
        } else if (hash.action === "pbms_analytics") {
            return HELP["analytics"];
        } else if (hash.model === "res.users") {
            if (hash.view_type === "form") {
                if (!hash.id) {
                    return HELP["new user"];
                }
                base = "user";
            } else {
                return HELP["user access settings"];
            }
        } else if (hash.model === "ir.module.module") {
            return HELP["developer apps"];
        } else if (hash.model === "res.config.settings") {
            return HELP["general settings"];
        } else if (hash.model === "g2p.farmer.registry") {
            return HELP["farmer registry"];
        } else if (hash.model === "g2p.student.registry") {
            return HELP["student registry"];
        } else if (hash.model === "g2p.bgtask.summary.wizard") {
            base = "cycle detail";
            if (tab.includes("envelope") || tab.includes("batch")) {
                return HELP["cycle detail::payments"];
            }
        } else if (hash.action === "nsipa_envelope_payments" || page.querySelector(".nsipa_payments_action")) {
            return HELP["payments"];
        } else if (hash.model === "g2p.program.definition" && hash.view_type === "form") {
            if (menu.includes("enrol") || menu.includes("enroll")) {
                return HELP["enrolment cycles::program"];
            }
            if (menu.includes("disbursement")) {
                return HELP["disbursement cycles::program"];
            }
            if (!hash.id) {
                return HELP["new program"];
            }
            base = "program";
            if (tab.includes("workflow")) {
                return HELP["program::workflow"];
            }
            if (tab.includes("cycles")) {
                return HELP["program::cycles"];
            }
        } else if (hash.model === "g2p.benefit.codes" && hash.view_type === "form") {
            return HELP[hash.id ? "transfer type" : "new transfer type"];
        } else if (hash.model === "g2p.warehouse" && hash.view_type === "form") {
            return HELP[hash.id ? "edit sponsor bank" : "new sponsor bank"];
        }

        if (tab && HELP[`${base}::${tab}`]) {
            return HELP[`${base}::${tab}`];
        }
        return HELP[base] || GENERIC;
    }

    _refresh() {
        const help = this._currentHelp();
        this.state.help = help;
        this.state.name = help.title;
    }

    toggle() {
        if (!this.state.open) {
            this._refresh();
        }
        this.state.open = !this.state.open;
    }

    // ------------------------------------------------------------------ template helpers

    get guideTitle() {
        return GUIDE_TITLES[this.state.help.guide] || "the full guide";
    }

    get relatedGuides() {
        return (this.state.help.related || [])
            .filter((id) => id !== this.state.help.guide)
            .map((id) => ({id, title: GUIDE_TITLES[id] || id}));
    }

    get aiUrl() {
        return AI_HELP_URL;
    }
}

registry.category("main_components").add("pbms_theme_nigeria.NsipaHelp", {Component: NsipaHelp});
