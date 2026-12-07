/** @odoo-module **/
// Payments screen (Disbursement Cycle > Disbursement Envelopes > View Payments).
// Same card look as the cycle's Beneficiaries tab (g2p_beneficiaries_card): count + search, table, Previous / Next.
// Above it, one chip per payment status (count and amount) that filters the table; Print prints the current filter.
// Rows are prepared server-side by action_nsipa_view_payments (models/payment_status.py).

import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const PAGE_SIZE = 15;
const MODEL = "nsipa.envelope.payment";
const STATUS_ORDER = ["paid", "reversed", "not_sent", "pending", "cancelled"];

export class NsipaEnvelopePayments extends Component {
    static template = "pbms_theme_nigeria.EnvelopePayments";
    static props = { "*": true };

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        const params = (this.props.action && this.props.action.params) || {};
        this.envelopeId = params.envelope_id;
        this.subtitle = params.subtitle || "";
        this.unit = params.unit || "";
        this.state = useState({
            summary: [],
            status: false,
            searchInput: "",
            searchText: "",
            records: [],
            total: 0,
            page: 1,
            loading: false,
            printing: false,
        });
        onWillStart(async () => {
            if (this.envelopeId) {
                await Promise.all([this.loadSummary(), this.fetch()]);
            }
        });
    }

    // ---------- data ----------
    async loadSummary() {
        const rows = await this.orm.call(MODEL, "nsipa_summary", [this.envelopeId]);
        rows.sort((a, b) => STATUS_ORDER.indexOf(a.status) - STATUS_ORDER.indexOf(b.status));
        this.state.summary = rows;
    }

    async fetch() {
        this.state.loading = true;
        try {
            const res = await this.orm.call(MODEL, "nsipa_page", [this.envelopeId], {
                status: this.state.status,
                search: this.state.searchText || false,
                offset: (this.state.page - 1) * PAGE_SIZE,
                limit: PAGE_SIZE,
            });
            this.state.records = res.records;
            this.state.total = res.total;
        } finally {
            this.state.loading = false;
        }
    }

    // ---------- helpers for the template ----------
    get allCount() {
        return this.state.summary.reduce((n, s) => n + s.count, 0);
    }
    get allAmount() {
        return this.state.summary.reduce((n, s) => n + (s.amount || 0), 0);
    }
    get totalPages() {
        return Math.max(1, Math.ceil(this.state.total / PAGE_SIZE));
    }
    get firstIndex() {
        return this.state.total ? (this.state.page - 1) * PAGE_SIZE + 1 : 0;
    }
    get lastIndex() {
        return Math.min(this.state.page * PAGE_SIZE, this.state.total);
    }
    money(value) {
        const n = Number(value || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
        return this.unit ? `${n} ${this.unit}` : n;
    }
    statusLabel(status) {
        const row = this.state.summary.find((s) => s.status === status);
        return row ? row.label : status;
    }

    // ---------- events ----------
    async onChip(status) {
        this.state.status = status;
        this.state.page = 1;
        await this.fetch();
    }
    onSearchInput(ev) {
        this.state.searchInput = ev.target.value;
    }
    async onSearchKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            await this.onSearch();
        }
    }
    async onSearch() {
        this.state.searchText = this.state.searchInput.trim();
        this.state.page = 1;
        await this.fetch();
    }
    async nextPage() {
        if (this.state.page < this.totalPages) {
            this.state.page++;
            await this.fetch();
        }
    }
    async prevPage() {
        if (this.state.page > 1) {
            this.state.page--;
            await this.fetch();
        }
    }
    async onPrint() {
        this.state.printing = true;
        try {
            const action = await this.orm.call(MODEL, "nsipa_print", [this.envelopeId], {
                status: this.state.status,
                search: this.state.searchText || false,
            });
            await this.actionService.doAction(action);
        } finally {
            this.state.printing = false;
        }
    }
    async onBack() {
        try {
            await this.actionService.restore();
        } catch {
            window.history.back(); // opened directly (e.g. after a page reload): nothing to restore
        }
    }
}

registry.category("actions").add("nsipa_envelope_payments", NsipaEnvelopePayments);
