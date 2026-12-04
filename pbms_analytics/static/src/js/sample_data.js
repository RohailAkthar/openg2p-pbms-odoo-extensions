/** @odoo-module **/
// Sample figures for the first version of the Analytics page, shaped on the PBMS models
// (g2p.program.definition, g2p.disbursement.cycle, G2P Bridge envelope and batch summaries).
// They are not live data: the page shows a "Sample data" badge while these are used.

export const SAMPLE = {
    isSample: true,
    programs: [
        {mnemonic: "NCTP-HUP", name: "Household Uplifting Cash Transfer", registry: "Household", status: "ACTIVE", benefit: "Cash", enrolled: 1486200},
        {mnemonic: "CCT-WOMEN", name: "Conditional Cash Transfer - Women", registry: "Individual", status: "ACTIVE", benefit: "Cash", enrolled: 612450},
        {mnemonic: "YOUTH-EMP", name: "Youth Employment Stipend", registry: "Individual", status: "ACTIVE", benefit: "Cash", enrolled: 241800},
        {mnemonic: "FARM-INPUT", name: "Farmer Input Support", registry: "Household", status: "ACTIVE", benefit: "In-kind", enrolled: 318600},
        {mnemonic: "SCH-FEED", name: "Home-Grown School Feeding", registry: "Individual", status: "PAUSED", benefit: "In-kind", enrolled: 0},
        {mnemonic: "ELDER-PEN", name: "Elderly Social Pension (pilot)", registry: "Individual", status: "CLOSED", benefit: "Cash", enrolled: 0},
    ],
    // Amount disbursed and beneficiaries paid per month (reconciled from the bank statement).
    monthly: [
        {month: "2026-01", paid: 1694592, amount: 42364800000},
        {month: "2026-02", paid: 1774048, amount: 44351200000},
        {month: "2026-03", paid: 1814289, amount: 45357225000},
        {month: "2026-04", paid: 1925482, amount: 48137050000},
        {month: "2026-05", paid: 1967302, amount: 49182550000},
        {month: "2026-06", paid: 1982280, amount: 49557000000},
        {month: "2026-07", paid: 2094237, amount: 52355925000},
        {month: "2026-08", paid: 2159563, amount: 53989075000},
        {month: "2026-09", paid: 2215426, amount: 55385650000},
        {month: "2026-10", paid: 2260878, amount: 56521950000},
        {month: "2026-11", paid: 2361420, amount: 59035500000},
    ],
    // Current cycle, G2P Bridge envelope summary.
    pipeline: {declared: 2412300, received: 2412300, shipped: 2398750, reconciled: 2361420, reversed: 18940},
    // Current cycle, G2P Bridge batch summary: batches by outcome at each step.
    batch: [
        {process: "Financial address resolution", success: 236, pending: 4, failed: 1},
        {process: "Sponsor bank dispatch", success: 228, pending: 9, failed: 4},
        {process: "Geo resolution", success: 241, pending: 0, failed: 0},
        {process: "Warehouse allocation", success: 31, pending: 2, failed: 1},
        {process: "Agency allocation", success: 29, pending: 3, failed: 2},
    ],
};
