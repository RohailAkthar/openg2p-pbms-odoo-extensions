/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";

// Columns searched by the search box, per target registry (household: head of household name only) (fields of the Odoo registry models, which
// get_beneficiaries turns into SQL for the registry database).
const SEARCH_FIELDS = {
    household: ["household_head_name"],
    farmer: ["name", "small_area_code", "large_area_code"],
    student: ["name", "institution_name"],
};

const PAGE_SIZE = 15;

export class G2PBeneficiariesComponent extends Component {
    static template = "g2p_beneficiaries_info_tpl";
    static props = {
        context: { type: Object, optional: true },
        resModel: { type: String, optional: true },
        "*": true,
    };

    setup() {
        this.orm = useService("orm");
        this.state = useState({
            records: [],
            page: 1,
            pageSize: PAGE_SIZE,
            totalCount: 0,
            totalPages: 1,
            target_registry: this.props.record.data.target_registry,
            searchInput: "",
            searchText: "",
            loading: false,
        });
        // Load the list as soon as the Beneficiaries tab is shown (no Search click needed).
        onWillStart(() => this._fetchRecords());
    }

    get firstIndex() {
        return this.state.totalCount ? (this.state.page - 1) * this.state.pageSize + 1 : 0;
    }

    get lastIndex() {
        return Math.min(this.state.page * this.state.pageSize, this.state.totalCount);
    }

    _buildDomain() {
        const text = (this.state.searchText || "").trim();
        const fields = SEARCH_FIELDS[this.state.target_registry] || [];
        if (!text || !fields.length) {
            return "[]";
        }
        const leaves = fields.map((f) => [f, "ilike", text]);
        const domain = [...Array(leaves.length - 1).fill("|"), ...leaves];
        return JSON.stringify(domain); // valid Python literal for safe_eval on the server
    }

    async _fetchRecords() {
        this.state.loading = true;
        try {
            const result = await this.orm.call(
                "g2p.bgtask.summary.wizard",
                "get_beneficiaries",
                [this.props.record.resId, this.state.page, this.state.pageSize, this._buildDomain()],
                {}
            );
            let records = [];
            let total = 0;
            if (result && result.message) {
                records = result.message.beneficiaries || [];
                total = result.message.total_beneficiary_count || 0;
            } else if (result && result.response_body && result.response_body.response_payload) {
                // v3.1.0 staff-portal API shape (also Odoo's fallback shape when the API call failed).
                const body = result.response_body;
                const payload = body.response_payload;
                const pagination = body.pagination_response || {};
                records = payload.beneficiaries || [];
                total =
                    pagination.number_of_items ??
                    payload.total_beneficiary_count ??
                    payload.beneficiary_count ??
                    0;
            } else if (result) {
                records = result.records || [];
                total = result.total_count || 0;
            }
            this.state.records = records;
            this.state.totalCount = total;
            this.state.totalPages = Math.max(1, Math.ceil(total / this.state.pageSize));
        } finally {
            this.state.loading = false;
        }
    }

    onSearchInput(ev) {
        this.state.searchInput = ev.target.value;
    }

    onSearchKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.onSearch();
        }
    }

    async onSearch() {
        this.state.searchText = this.state.searchInput;
        this.state.page = 1;
        await this._fetchRecords();
    }

    async nextPage() {
        if (this.state.page < this.state.totalPages) {
            this.state.page++;
            await this._fetchRecords();
        }
    }

    async firstPage() {
        if (this.state.page !== 1) {
            this.state.page = 1;
            await this._fetchRecords();
        }
    }

    async lastPage() {
        if (this.state.page !== this.state.totalPages) {
            this.state.page = this.state.totalPages;
            await this._fetchRecords();
        }
    }

    async prevPage() {
        if (this.state.page > 1) {
            this.state.page--;
            await this._fetchRecords();
        }
    }
}

export const g2pBeneficiariesWidget = {
    component: G2PBeneficiariesComponent,
    extractProps({ attrs }, dynamicInfo) {
        return {
            resModel: attrs.model,
            context: dynamicInfo.context,
        };
    },
};
registry.category("view_widgets").add("g2p_beneficiaries_widget", g2pBeneficiariesWidget);
