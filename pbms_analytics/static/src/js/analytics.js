/** @odoo-module **/
import {Component, onWillStart, useState} from "@odoo/owl";
import {registry} from "@web/core/registry";
import {useService} from "@web/core/utils/hooks";

// Palette shared with the NSIPA look; the four outcome colours pass the colour-blind check (dataviz validator).
const C = {
    green: "#3b8758",
    blue: "#6a7fc0",
    red: "#b5523b",
    orange: "#d08b2c",
    track: "#e6ece6",
    text: "#1f2a24",
};
const STATUS_COLORS = {
    ok: ["#dcefe2", "#1c5a35"],
    warn: ["#fbecd2", "#7a4b0e"],
    bad: ["#f7dcd5", "#8a2f1c"],
    none: ["#eceeea", "#4a5650"],
};
// Only System Administration may see this page (the menu and the server check the same group).
const ACCESS_GROUP = "pbms_rbac_nigeria.group_system_administration";
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const fmtInt = (v) => Math.round(+v || 0).toLocaleString("en-US");
const fmtPct = (v) => Math.round(v) + "%";
const fmtCount = (v) => (v >= 1e6 ? (v / 1e6).toFixed(2) + "m" : fmtInt(v));
const fmtNaira = (v) => {
    const a = Math.abs(v);
    if (a >= 1e12) return "₦" + (v / 1e12).toFixed(2) + "trn";
    if (a >= 1e9) return "₦" + (v / 1e9).toFixed(1) + "bn";
    if (a >= 1e6) return "₦" + (v / 1e6).toFixed(1) + "m";
    return "₦" + fmtInt(v);
};
const fmtNairaAxis = (v) => {
    if (v === 0) return "0";
    if (v >= 1e9) return "₦" + +(v / 1e9).toFixed(1) + "bn";
    if (v >= 1e6) return "₦" + +(v / 1e6).toFixed(1) + "m";
    if (v >= 1e3) return "₦" + +(v / 1e3).toFixed(1) + "k";
    return "₦" + v;
};
const monShort = (m) => MONTHS[parseInt(m.slice(5, 7), 10) - 1];
const monLong = (m) => (m ? `${monShort(m)} ${m.slice(0, 4)}` : "—");
const fmtDate = (d) => (d ? `${parseInt(d.slice(8, 10), 10)} ${monShort(d)} ${d.slice(0, 4)}` : "");

// A rounded axis maximum split into 4 even steps, e.g. 31bn -> 40bn in steps of 10bn.
function niceScale(max, steps = 4) {
    if (!max) return {max: 1, step: 0.25};
    const raw = (max * 1.1) / steps;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const step = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].map((m) => m * mag).find((s) => s >= raw);
    return {max: step * steps, step};
}

// Ring segment from angle a0 to a1 (radians, clockwise from 12 o'clock).
function arcPath(cx, cy, r0, r1, a0, a1) {
    const p = (r, a) => [cx + r * Math.sin(a), cy - r * Math.cos(a)];
    const large = a1 - a0 > Math.PI ? 1 : 0;
    const [x0, y0] = p(r1, a0);
    const [x1, y1] = p(r1, a1);
    const [x2, y2] = p(r0, a1);
    const [x3, y3] = p(r0, a0);
    return `M${x0},${y0}A${r1},${r1} 0 ${large} 1 ${x1},${y1}L${x2},${y2}A${r0},${r0} 0 ${large} 0 ${x3},${y3}Z`;
}

export class PbmsAnalytics extends Component {
    static template = "pbms_analytics.Dashboard";
    static props = ["*"];

    setup() {
        this.C = C;
        this.fmt = {int: fmtInt, pct: fmtPct, count: fmtCount, naira: fmtNaira, month: monLong};
        this.state = useState({tip: null, focus: null, allowed: false, data: null, loading: false, error: null, sel: "all", cycleId: null});
        this.orm = useService("orm");
        const user = useService("user");
        onWillStart(async () => {
            this.state.allowed = await user.hasGroup(ACCESS_GROUP);
            if (this.state.allowed) {
                await this.load();
            }
        });
    }

    // Live figures from PBMS and the G2P Bridge DB (models/analytics.py).
    async load() {
        this.state.loading = true;
        try {
            this.state.data = await this.orm.call("pbms.analytics", "get_dashboard_data", []);
            this.state.error = null;
            if (this.state.sel !== "all" && !this.data.programs.some((p) => String(p.id) === this.state.sel)) {
                this.state.sel = "all";
            }
            if (this.state.cycleId && !this.cycleOptions.some((c) => String(c.cycleId) === this.state.cycleId)) {
                this.state.cycleId = null;
            }
        } catch (e) {
            this.state.error = (e && e.data && e.data.message) || (e && e.message) || "Could not load the figures.";
        } finally {
            this.state.loading = false;
        }
    }

    get data() {
        return this.state.data;
    }

    get bridgeOk() {
        return Boolean(this.data && this.data.bridge && this.data.bridge.ok);
    }

    select(sel) {
        this.state.sel = sel;
        this.state.cycleId = null;
        this.hideTip();
    }

    selectCycle(ev) {
        const id = ev.target.value;
        this.state.cycleId = id && id !== String(this.cycleOptions[0]?.cycleId) ? id : null;
        this.hideTip();
    }

    // ---- Cycle filter: past cycles of the selected programme, newest first ----
    get cycleOptions() {
        if (this.state.sel === "all") return [];
        const chosen = this.state.cycleId;
        return ((this.data.history || {})[this.state.sel] || []).map((c, i) => ({
            ...c,
            selected: chosen ? String(c.cycleId) === chosen : i === 0,
            label: [c.cycleName || "Cycle", fmtDate(c.scheduleDate), i === 0 ? "latest" : ""].filter(Boolean).join(" · "),
        }));
    }

    get cyclePlaceholder() {
        return "No cycle sent to the bank yet";
    }

    get pastCycle() {
        const id = this.state.cycleId;
        return id ? this.cycleOptions.find((c) => String(c.cycleId) === id) || null : null;
    }

    // ---- Programme filter ----
    get pills() {
        return [{key: "all", label: "All programmes"}].concat(
            this.data.programs.map((p) => ({key: String(p.id), label: p.name}))
        );
    }

    get selectedPrograms() {
        const sel = this.state.sel;
        return sel === "all" ? this.data.programs : this.data.programs.filter((p) => String(p.id) === sel);
    }

    // Current cycle of the selection: the selected programme's, or the sum over programmes that have one.
    get cycle() {
        const past = this.pastCycle;
        if (past) {
            return {...past, latestMonth: past.scheduleDate ? past.scheduleDate.slice(0, 7) : null};
        }
        const rows = this.selectedPrograms.map((p) => this.data.cycles[String(p.id)]).filter(Boolean);
        if (!rows.length) return null;
        const sum = (k) => rows.reduce((s, r) => s + (r[k] || 0), 0);
        const dates = rows.map((r) => r.scheduleDate).filter(Boolean).sort();
        return {
            due: sum("due"),
            paid: sum("paid"),
            returned: sum("returned"),
            noAccount: sum("noAccount"),
            awaiting: sum("awaiting"),
            cycleName: rows.length === 1 ? rows[0].cycleName : `${rows.length} programmes`,
            latestMonth: dates.length ? dates[dates.length - 1].slice(0, 7) : null,
        };
    }

    get months() {
        const key = this.state.sel;
        const rows = (this.data.monthly && this.data.monthly[key]) || [];
        return [...rows].sort((a, b) => (a.month < b.month ? -1 : 1));
    }

    // ---- Headline figures ----
    get kpis() {
        const progs = this.selectedPrograms;
        const all = this.state.sel === "all";
        const enrolled = progs.reduce((s, p) => s + (p.enrolled || 0), 0);
        const cy = this.cycle;
        const months = this.months;
        const ytd = months.reduce((s, r) => s + r.amount, 0);
        const na = this.bridgeOk ? "No payment sent to the bank yet" : "Payment figures unavailable";
        return [
            {
                key: "enrolled",
                label: "Beneficiaries enrolled",
                value: fmtCount(enrolled),
                note: all ? `total enrolments, ${progs.length} active programme${progs.length === 1 ? "" : "s"}` : "latest approved enrolment",
            },
            {
                key: "paid",
                label: "Paid this cycle",
                value: cy ? fmtCount(cy.paid) : "—",
                note: cy ? `${fmtPct(cy.due ? (cy.paid / cy.due) * 100 : 0)} of the ${fmtCount(cy.due)} due` : na,
                bar: cy && cy.due ? (cy.paid / cy.due) * 100 : null,
            },
            {
                key: "ytd",
                label: "Paid out this year",
                value: this.bridgeOk ? fmtNaira(ytd) : "—",
                note: !this.bridgeOk
                    ? na
                    : !months.length
                    ? "nothing credited yet this year"
                    : months.length === 1
                    ? monLong(months[0].month)
                    : `${monShort(months[0].month)} to ${monShort(months[months.length - 1].month)}`,
            },
            {
                key: "noaccount",
                label: "Not reached: no bank account",
                value: cy ? fmtCount(cy.noAccount) : "—",
                note: cy ? `${fmtPct(cy.due ? (cy.noAccount / cy.due) * 100 : 0)} of this cycle` : na,
                color: "#3f55a0",
            },
        ];
    }

    // Header line: "Latest cycle Dec 2026", or the chosen past cycle.
    get cycleLine() {
        const cy = this.cycle;
        const month = cy && cy.latestMonth ? monLong(cy.latestMonth) : "—";
        return this.pastCycle ? `${this.pastCycle.cycleName || "Cycle"}, ${month}` : `Latest cycle ${month}`;
    }

    // ---- Money paid by month: area chart ----
    get trend() {
        const W = 760, H = 300, L = 64, R = 24, T = 34, B = 32;
        const rows = this.months;
        const {max, step} = niceScale(Math.max(...rows.map((r) => r.amount), 0));
        const n = rows.length;
        const x = (i) => (n > 1 ? L + (i * (W - L - R)) / (n - 1) : (L + W - R) / 2);
        const y = (v) => H - B - (v / max) * (H - B - T);
        const points = rows.map((r, i) => ({...r, i, x: x(i), y: y(r.amount), label: monShort(r.month)}));
        const line = points.map((p, i) => `${i ? "L" : "M"}${p.x},${p.y}`).join("");
        const area = n > 1 ? `${line}L${points[n - 1].x},${y(0)}L${points[0].x},${y(0)}Z` : "";
        const ticks = [];
        for (let k = 0; k <= 4; k++) {
            ticks.push({v: k, y: y(step * k), label: fmtNairaAxis(step * k)});
        }
        const colW = n > 1 ? (W - L - R) / (n - 1) : W - L - R;
        const last = points[n - 1];
        return {W, H, L, R, B, points, line, area, ticks, colW, last, single: n === 1, base: y(0)};
    }

    // ---- Who was paid this cycle: donut ----
    get outcome() {
        const cy = this.cycle;
        const rows = [
            {label: "Paid", value: cy ? cy.paid : 0, color: C.green},
            {label: "No bank account", value: cy ? cy.noAccount : 0, color: C.blue},
            {label: "Returned by bank", value: cy ? cy.returned : 0, color: C.red},
            {label: "Awaiting confirmation", value: cy ? cy.awaiting : 0, color: C.orange},
        ];
        const total = rows.reduce((s, r) => s + r.value, 0);
        const S = 200, R = S / 2, pad = 0.012;
        let a = 0;
        for (const r of rows) {
            r.pct = total ? (r.value / total) * 100 : 0;
            const a1 = a + (total ? (r.value / total) * 2 * Math.PI : 0);
            r.d = r.value ? arcPath(R, R, R * 0.68, R - 2, a + pad, Math.max(a + pad, a1 - pad)) : "";
            a = a1;
        }
        return {S, R, rows, drawn: rows.filter((r) => r.value > 0), centre: cy && cy.due ? fmtPct((cy.paid / cy.due) * 100) : "—"};
    }

    // ---- Programmes at a glance ----
    get programmeRows() {
        const sel = this.state.sel;
        return this.data.programs.map((p) => {
            const cy = this.data.cycles[String(p.id)];
            const share = cy && cy.due ? (cy.paid / cy.due) * 100 : null;
            const [bg, fg] = STATUS_COLORS[p.statusKey] || STATUS_COLORS.none;
            return {
                key: String(p.id),
                name: p.name,
                enrolled: fmtInt(p.enrolled),
                paid: cy ? fmtInt(cy.paid) : "—",
                cycleName: cy ? cy.cycleName : p.latestCycleName,
                share,
                status: p.statusLabel,
                chipStyle: `background: ${bg}; color: ${fg}`,
                cls: sel === "all" ? "" : sel === String(p.id) ? "pba_row_on" : "pba_row_off",
            };
        });
    }

    // ---- Tooltip ----
    showTip(ev, lines) {
        const w = 260;
        const x = ev.clientX + 14 + w > window.innerWidth ? ev.clientX - w - 14 : ev.clientX + 14;
        this.state.tip = {x, y: ev.clientY + 14, lines: lines.filter(Boolean)};
    }

    hideTip() {
        this.state.tip = null;
        this.state.focus = null;
    }

    onTrendHover(ev, p) {
        this.state.focus = p.i;
        this.showTip(ev, [monLong(p.month), `${fmtNaira(p.amount)} paid`, `${fmtInt(p.paid)} households paid`]);
    }
}

registry.category("actions").add("pbms_analytics", PbmsAnalytics);
