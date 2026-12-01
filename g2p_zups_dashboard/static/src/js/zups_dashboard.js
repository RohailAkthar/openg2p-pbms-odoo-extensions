/** @odoo-module **/
import { Component, useState, onWillStart, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { session } from "@web/session";
import { ZupsMap } from "@g2p_zups_dashboard/js/zups_map";

const MODEL = "g2p.zups.dashboard.logic";

const AGE_LABELS = {
    "u70": "Under 70", "70-75": "70-75", "76-80": "76-80", "81-85": "81-85", "86-90": "86-90",
    "91-95": "91-95", "96-100": "96-100", "101+": "101+", "unknown": "Unknown",
};
const AGE_COLORS = {
    "u70": "#94a3b8", "70-75": "#4f80ee", "76-80": "#d9559b", "81-85": "#8b5cf6", "86-90": "#34b27b",
    "91-95": "#e8a23a", "96-100": "#06b6d4", "101+": "#ef4444", "unknown": "#cbd5e1",
};
const GENDER_COLORS = { male: "#2a3fae", female: "#98a3bd", unknown: "#cbd5e1" };
const STATUS_COLORS = { active: "#1f9d6b", suspended: "#e0a02e", deceased: "#8590ae", inactive: "#b8c0d4" };
const STATUS_ORDER = ["active", "suspended", "deceased", "inactive"];
// Same colours the existing dashboards use for the five regions.
const REGION_COLORS = { TZ06: "#34d399", TZ07: "#60a5fa", TZ10: "#fbbf24", TZ11: "#f87171", TZ15: "#a78bfa" };

const T = {
    en: {
        title: "ZUPS Dashboard", logout: "Logout", refine: "Refine data", language: "Language",
        registry: "Pensioner Registry", beneficiaries: "Beneficiaries",
        region: "Region", district: "District", gender: "Gender", status: "Status", age: "Age Bracket",
        program: "Program", month: "Month (cycle)",
        allRegions: "All Regions", allDistricts: "All Districts", allGenders: "All Genders", allStatuses: "All Statuses",
        allAges: "All Ages", allPrograms: "All Programs", allMonths: "All Months",
        male: "Male", female: "Female", unknown: "Unknown", other: "Other",
        active: "Active", suspended: "Suspended", deceased: "Deceased", inactive: "Inactive",
        totalPensioners: "Total pensioners", enrolled: "Enrolled beneficiaries",
        disbursed: "Total disbursed", budget: "Budget allocated",
        ageDist: "Age distribution", genderSplit: "Gender split", regionDist: "Region distribution",
        statusT: "Status", count: "Count", amount: "Amount", currency: "Currency", rate: "1 USD =",
        reset: "Reset filters", loading: "Updating data...", noData: "No data",
        error: "Could not read the dashboard databases. Check the dashboard database settings.",
        monthNote: "Month shows the people and amounts in that disbursement cycle.",
        total: "Total", of: "of", registered: "registered",
    },
    sw: {
        title: "Dashibodi ya ZUPS", logout: "Toka", refine: "Chuja data", language: "Lugha",
        registry: "Daftari la Wastaafu", beneficiaries: "Walengwa",
        region: "Mkoa", district: "Wilaya", gender: "Jinsia", status: "Hali", age: "Kundi la umri",
        program: "Programu", month: "Mwezi (mzunguko)",
        allRegions: "Mikoa yote", allDistricts: "Wilaya zote", allGenders: "Jinsia zote", allStatuses: "Hali zote",
        allAges: "Umri wote", allPrograms: "Programu zote", allMonths: "Miezi yote",
        male: "Me", female: "Ke", unknown: "Haijulikani", other: "Wengine",
        active: "Hai", suspended: "Amesimamishwa", deceased: "Amefariki", inactive: "Hafanyi kazi",
        totalPensioners: "Jumla ya wastaafu", enrolled: "Walengwa walioandikishwa",
        disbursed: "Jumla iliyolipwa", budget: "Bajeti iliyotengwa",
        ageDist: "Mgawanyo wa umri", genderSplit: "Mgawanyo wa jinsia", regionDist: "Mgawanyo wa mikoa",
        statusT: "Hali", count: "Idadi", amount: "Kiasi", currency: "Sarafu", rate: "USD 1 =",
        reset: "Weka upya vichujio", loading: "Inasasisha data...", noData: "Hakuna data",
        error: "Imeshindwa kusoma hifadhidata za dashibodi. Angalia mipangilio ya hifadhidata.",
        monthNote: "Mwezi unaonyesha watu na kiasi katika mzunguko huo wa malipo.",
        total: "Jumla", of: "kati ya", registered: "waliosajiliwa",
    },
};

// The Pensioner Registry opens on Active pensioners, so the total is the active count.
const DEFAULT_STATUS = "active";
const emptyFilters = () => ({
    region: null, district: null, gender: null, age_bucket: null, status: DEFAULT_STATUS, program_id: null, cycle_id: null,
});

export class ZupsDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.state = useState({
            ready: false,
            loading: false,
            init: { can_registry: false, can_beneficiary: false, regions: [], districts: [], programs: [], cycles: [] },
            geojson: { provinces: { type: "FeatureCollection", features: [] }, districts: { type: "FeatureCollection", features: [] } },
            tab: "registry",
            lang: window.localStorage.getItem("zups_dashboard_lang") === "sw" ? "sw" : "en",
            currency: "TZS",
            rate: 2600,
            filters: emptyFilters(),
            registry: null,
            ben: null,
        });
        this.requestId = 0;
        // Like the existing dashboards: hide the Odoo top bar while this page is open,
        // so everything fits on one screen.
        document.body.classList.add("o_zups_dashboard_mode");
        onWillUnmount(() => {
            let standalone = false;
            try {
                standalone = sessionStorage.getItem("o_zups_view") === "1";
            } catch (e) {
                /* ignore */
            }
            if (!standalone) document.body.classList.remove("o_zups_dashboard_mode");
        });
        this.onMapClick = this.onMapClick.bind(this);
        this.moneyFn = this.money.bind(this);
        this.userName = session.name || session.username || "";

        onWillStart(async () => {
            const init = await this.orm.call(MODEL, "get_init", []);
            this.state.init = init;
            this.state.rate = init.usd_rate || 2600;
            this.state.tab = init.can_registry ? "registry" : "beneficiary";
            if (this.state.tab !== "registry") this.state.filters.status = null;
            this.state.geojson = await this.orm.call(MODEL, "get_map_geojson", []);
            await this.fetchData();
            this.state.ready = true;
        });
    }

    // ---------- helpers ----------
    tr(key) {
        return (T[this.state.lang] && T[this.state.lang][key]) || T.en[key] || key;
    }
    fmt(n) {
        return Number(n || 0).toLocaleString("en-US");
    }
    money(v) {
        if (this.state.currency === "USD") {
            return "$" + Math.round((v || 0) / (this.state.rate || 1)).toLocaleString("en-US");
        }
        return "TSh " + Math.round(v || 0).toLocaleString("en-US");
    }
    pct(part, total) {
        return total ? Math.round((part / total) * 100) : 0;
    }
    ageLabel(key) {
        return key === "unknown" ? this.tr("unknown") : AGE_LABELS[key] || key;
    }
    ageColor(key) {
        return AGE_COLORS[key] || "#94a3b8";
    }
    get isRegistry() {
        return this.state.tab === "registry";
    }
    get isSw() {
        return this.state.lang === "sw";
    }
    // The map identifies regions by its own id (TZ06 ...), sent by the server as map_id.
    get regionCodeToName() {
        const out = {};
        for (const r of this.state.init.regions) out[r.map_id || r.code] = r.name;
        return out;
    }
    get regionNameToCode() {
        const out = {};
        for (const r of this.state.init.regions) out[r.name] = r.map_id || r.code;
        return out;
    }
    regionColor(name) {
        return REGION_COLORS[this.regionNameToCode[name]] || "#94a3b8";
    }
    get districtOptions() {
        const region = this.state.init.regions.find((r) => r.name === this.state.filters.region);
        return this.state.init.districts.filter((d) => !region || d.region_code === region.code);
    }
    get cycleOptions() {
        const pid = this.state.filters.program_id;
        return this.state.init.cycles.filter((c) => !pid || c.program_id === pid);
    }
    get hasFilters() {
        const base = emptyFilters();
        const f = this.state.filters;
        return Object.keys(f).some((k) => (k === "status" && !this.isRegistry ? false : f[k] !== base[k]));
    }
    get registeredAll() {
        const st = (this.state.registry && this.state.registry.status) || {};
        return STATUS_ORDER.reduce((a, k) => a + (st[k] || 0), 0);
    }
    // Region counts by name: the map labels each region with its own count.
    get mapRegionData() {
        const d = this.data;
        if (!d || d.ok === false) return undefined;
        if (this.isRegistry) return d.region || {};
        const out = {};
        for (const [name, v] of Object.entries(d.region || {})) out[name] = v.count;
        return out;
    }
    get data() {
        return this.isRegistry ? this.state.registry : this.state.ben;
    }
    get failed() {
        return this.state.ready && this.data && this.data.ok === false;
    }

    // ---------- data ----------
    async fetchData() {
        const id = ++this.requestId;
        this.state.loading = true;
        try {
            const filters = { ...this.state.filters };
            let data;
            if (this.isRegistry) {
                data = await this.orm.call(MODEL, "get_registry_data", [], { filters });
                if (id === this.requestId) this.state.registry = data;
            } else {
                data = await this.orm.call(MODEL, "get_beneficiary_data", [], { filters });
                if (id === this.requestId) this.state.ben = data;
            }
        } catch (error) {
            console.error("ZUPS dashboard: could not load data", error);
            if (id === this.requestId) {
                if (this.isRegistry) this.state.registry = { ok: false };
                else this.state.ben = { ok: false };
            }
        } finally {
            if (id === this.requestId) this.state.loading = false;
        }
    }

    setTab(tab) {
        if (tab === this.state.tab) return;
        if (tab === "registry" && !this.state.init.can_registry) return;
        if (tab === "beneficiary" && !this.state.init.can_beneficiary) return;
        this.state.tab = tab;
        // Filters that only exist on the other tab are cleared.
        if (tab === "registry") {
            this.state.filters.program_id = null;
            this.state.filters.cycle_id = null;
            this.state.filters.status = DEFAULT_STATUS;
        } else {
            this.state.filters.status = null;
        }
        this.fetchData();
    }
    setFilter(key, value) {
        const f = this.state.filters;
        f[key] = value === "" || value === null || value === undefined ? null : value;
        if (key === "region") f.district = null;
        if (key === "program_id") {
            f.program_id = f.program_id ? parseInt(f.program_id, 10) : null;
            f.cycle_id = null;
        }
        if (key === "cycle_id") f.cycle_id = f.cycle_id ? parseInt(f.cycle_id, 10) : null;
        this.fetchData();
    }
    toggleStatus(key) {
        this.state.filters.status = this.state.filters.status === key ? null : key;
        this.fetchData();
    }
    resetFilters() {
        this.state.filters = emptyFilters();
        if (!this.isRegistry) this.state.filters.status = null;
        this.fetchData();
    }
    onMapClick(payload) {
        if (!payload) return;
        const f = this.state.filters;
        let changed = false;
        if (payload.region !== undefined) {
            const name = payload.region ? this.regionCodeToName[payload.region] || null : null;
            if (f.region !== name) {
                f.region = name;
                f.district = null;
                changed = true;
            }
        }
        if (payload.district !== undefined && payload.district !== null) {
            f.district = f.district === payload.district ? null : payload.district;
            changed = true;
        }
        if (changed) this.fetchData();
    }
    setLang(lang) {
        this.state.lang = lang;
        try {
            window.localStorage.setItem("zups_dashboard_lang", lang);
        } catch (e) {
            /* storage may be blocked */
        }
    }
    setCurrency(cur) {
        this.state.currency = cur;
    }
    setRate(value) {
        const v = parseFloat(value);
        if (v > 0) this.state.rate = v;
    }

    // ---------- view models ----------
    pie(parts, donut) {
        const total = parts.reduce((a, p) => a + p.value, 0);
        if (!total) return [];
        const R = 90, r = donut ? 52 : 0, cx = 100, cy = 100;
        let a0 = -Math.PI / 2;
        const out = [];
        for (const p of parts) {
            if (!p.value) continue;
            const frac = Math.min(p.value / total, 0.9999);
            const a1 = a0 + frac * 2 * Math.PI;
            const big = a1 - a0 > Math.PI ? 1 : 0;
            const pt = (a, rad) => `${(cx + rad * Math.cos(a)).toFixed(2)} ${(cy + rad * Math.sin(a)).toFixed(2)}`;
            const d = donut
                ? `M${pt(a0, R)}A${R} ${R} 0 ${big} 1 ${pt(a1, R)}L${pt(a1, r)}A${r} ${r} 0 ${big} 0 ${pt(a0, r)}Z`
                : `M${cx} ${cy}L${pt(a0, R)}A${R} ${R} 0 ${big} 1 ${pt(a1, R)}Z`;
            out.push({ ...p, d, share: Math.round((p.value / total) * 100) });
            a0 = a1;
        }
        return out;
    }
    get agePie() {
        const age = (this.data && this.data.age) || {};
        const dim = this.state.filters.age_bucket;
        const parts = Object.keys(age).map((k) => ({
            key: k, label: this.ageLabel(k), value: age[k], color: this.ageColor(k), dim: dim && dim !== k,
        }));
        return this.pie(parts, false);
    }
    get genderPie() {
        const g = (this.data && this.data.gender) || {};
        const dim = this.state.filters.gender;
        const parts = ["male", "female", "unknown"].map((k) => ({
            key: k, label: this.tr(k), value: g[k] || 0, color: GENDER_COLORS[k], dim: dim && dim !== k,
        }));
        return this.pie(parts, true);
    }
    get statusTiles() {
        const st = (this.state.registry && this.state.registry.status) || {};
        const total = STATUS_ORDER.reduce((a, k) => a + (st[k] || 0), 0);
        return STATUS_ORDER.map((k) => ({
            key: k, label: this.tr(k), value: st[k] || 0, share: total ? ((st[k] || 0) / total) * 100 : 0,
            color: STATUS_COLORS[k], dim: this.state.filters.status && this.state.filters.status !== k,
        }));
    }
    // Rows for the region chart: registry (count) or beneficiaries (count and amount).
    get regionRows() {
        const d = this.data;
        if (!d || d.ok === false) return [];
        const names = this.state.init.regions.map((r) => r.name);
        const src = this.isRegistry ? d.region || {} : d.region || {};
        for (const n of Object.keys(src)) if (!names.includes(n)) names.push(n);
        const rows = names.map((name) => {
            const v = src[name];
            const count = this.isRegistry ? v || 0 : (v && v.count) || 0;
            const amount = this.isRegistry ? 0 : (v && v.amount) || 0;
            return { name: name === "Unknown" ? this.tr("unknown") : name, raw: name, count, amount, color: this.regionColor(name) };
        }).filter((r) => r.count || this.state.init.regions.some((x) => x.name === r.raw));
        const totalCount = rows.reduce((a, r) => a + r.count, 0);
        const totalAmount = rows.reduce((a, r) => a + r.amount, 0);
        const maxCount = Math.max(1, ...rows.map((r) => r.count));
        const maxAmount = Math.max(1, ...rows.map((r) => r.amount));
        const sel = this.state.filters.region;
        return rows.map((r) => ({
            ...r,
            countPct: this.pct(r.count, totalCount),
            amountPct: this.pct(r.amount, totalAmount),
            countW: Math.max((r.count / maxCount) * 100, r.count ? 1 : 0),
            amountW: Math.max((r.amount / maxAmount) * 100, r.amount ? 1 : 0),
            dim: sel && sel !== r.raw,
        }));
    }
    get mapData() {
        const d = this.data;
        if (!d || d.ok === false) return {};
        return this.isRegistry ? d.map_data || {} : d.map_count || {};
    }
    // Amounts (numbers) keyed by the shape names of the map: provinces by their
    // registry code, districts by name (the map matches district names loosely).
    get mapExtra() {
        const d = this.state.ben;
        if (this.isRegistry || !d || d.ok === false) return undefined;
        const extra = {};
        const codeToName = this.regionCodeToName;
        for (const f of this.state.geojson.provinces.features || []) {
            const dbName = codeToName[f.properties && f.properties.id];
            const v = dbName && (d.region || {})[dbName];
            if (v) extra[f.properties.name] = v.amount;
        }
        for (const [name, v] of Object.entries(d.map_amount || {})) extra[name] = v;
        return extra;
    }
    get mapFilters() {
        // The map matches a region by its code first.
        return { region: this.regionNameToCode[this.state.filters.region] || null };
    }
    logout() {
        window.location.href = "/web/session/logout?redirect=/web";
    }
    get kpiTitle() {
        if (!this.isRegistry) return this.tr("enrolled");
        const st = this.state.filters.status;
        return this.tr("totalPensioners") + (st ? " · " + this.tr(st) : "");
    }
    get kpiValue() {
        const d = this.data;
        if (!d || d.ok === false) return 0;
        return this.isRegistry ? d.total : d.kpi.total_enrolled;
    }
}

ZupsDashboard.template = "g2p_zups_dashboard.Main";
ZupsDashboard.components = { ZupsMap };
registry.category("actions").add("zups_dashboard_main", ZupsDashboard);
