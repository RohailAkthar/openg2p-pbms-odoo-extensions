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

// ---- Households by state (map) ----
// Same look as the NSR staff portal's Analytics map (NigeriaStateMap.tsx): 5 green steps, gold border on hover.
const MAP = {
    none: "#EEF3F0",
    steps: ["#D7EBDF", "#A9D5BD", "#6FBC95", "#2F9A6B", "#0B5D3B"],
    gold: "#D98200",
    ink: "#10261B",
    background: "#F7FAF8",
};
const STATES_URL = "/pbms_analytics/static/src/data/nigeria_states.json";
const MAP_W = 800;
const MAP_PAD = 8;
let statesPromise = null;

// State borders (Natural Earth, same file as the server uses), projected once per browser tab into SVG paths.
// Outer rings only: holes (the Lagos Lagoon) would show as white blobs on a shaded map.
function loadStateShapes() {
    statesPromise =
        statesPromise ||
        fetch(STATES_URL)
            .then((r) => {
                if (!r.ok) throw new Error(`HTTP ${r.status}`);
                return r.json();
            })
            .then((rows) => {
                const rings = rows.flatMap((s) => s.polygons.map((p) => p[0]));
                const xs = rings.flatMap((r) => r.map((p) => p[0]));
                const ys = rings.flatMap((r) => r.map((p) => p[1]));
                const [west, east, south, north] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
                // Equirectangular, with longitude shortened by cos(mid-latitude) so the country keeps its shape.
                const kx = Math.cos((((south + north) / 2) * Math.PI) / 180);
                const scale = (MAP_W - 2 * MAP_PAD) / ((east - west) * kx);
                const px = (lng, lat) => [
                    +(MAP_PAD + (lng - west) * kx * scale).toFixed(1),
                    +(MAP_PAD + (north - lat) * scale).toFixed(1),
                ];
                const height = Math.ceil(2 * MAP_PAD + (north - south) * scale);
                const shapes = rows.map((s) => {
                    const [lx, ly] = px(s.label[1], s.label[0]);
                    return {
                        name: s.name,
                        short: s.name === "Federal Capital Territory" ? "FCT" : s.name,
                        d: s.polygons
                            .map((p) => "M" + p[0].map(([lng, lat]) => px(lng, lat).join(",")).join("L") + "Z")
                            .join(""),
                        lx,
                        ly,
                    };
                });
                return {width: MAP_W, height, shapes};
            })
            .catch((e) => {
                statesPromise = null; // try again on the next visit
                throw e;
            });
    return statesPromise;
}

// Upper bounds of up to k shading classes over the non-zero counts (quantiles, as in the NSR map).
function classBreaks(values, k = 5) {
    const sorted = values.filter((v) => v > 0).sort((a, b) => a - b);
    const distinct = [...new Set(sorted)];
    if (distinct.length <= k) return distinct;
    const breaks = [];
    for (let i = 1; i <= k; i++) {
        const v = sorted[Math.ceil((i / k) * sorted.length) - 1];
        if (!breaks.includes(v)) breaks.push(v);
    }
    return breaks;
}
const classOf = (value, breaks) => (value > 0 ? breaks.findIndex((b) => value <= b) : -1);
const classLabels = (breaks) =>
    breaks.map((b, i) => {
        const from = i === 0 ? 1 : breaks[i - 1] + 1;
        return from === b ? fmtInt(b) : `${fmtInt(from)}–${fmtInt(b)}`;
    });
// Spread m classes over the 5 steps, so 2 classes are light and dark rather than the two palest.
const stepColours = (m) =>
    m <= 1
        ? [MAP.steps[3]]
        : Array.from({length: m}, (_, i) => MAP.steps[Math.round((i * (MAP.steps.length - 1)) / (m - 1))]);
const households = (n) => `${fmtInt(n)} household${n === 1 ? "" : "s"}`;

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
        this.MAP = MAP;
        this.state = useState({
            tip: null, focus: null, allowed: false, data: null, loading: false, error: null, sel: "all", cycleId: null,
            hoverState: null, shapesError: null,
        });
        // Projected state borders: large and never changed, so kept out of the reactive state.
        this.shapes = null;
        this.orm = useService("orm");
        const user = useService("user");
        onWillStart(async () => {
            this.state.allowed = await user.hasGroup(ACCESS_GROUP);
            if (this.state.allowed) {
                await Promise.all([this.load(), this.loadShapes()]);
            }
        });
    }

    async loadShapes() {
        try {
            this.shapes = await loadStateShapes();
            this.state.shapesError = null;
        } catch (e) {
            this.state.shapesError = `State borders could not be loaded (${(e && e.message) || e}).`;
        }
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
                note: cy ? `${fmtPct(cy.due ? (cy.paid / cy.due) * 100 : 0)} of the ${fmtCount(cy.due)} in this cycle` : na,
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

    // ---- Households by state: the selected cycle, or each selected programme's latest cycle ----
    get stateMap() {
        const map = this.data.map || {ok: false, message: "", cycles: {}};
        const past = this.pastCycle;
        const picks = past
            ? [[this.state.sel, String(past.cycleId)]]
            : this.selectedPrograms
                  .map((p) => [String(p.id), this.data.cycles[String(p.id)]])
                  .filter(([, cy]) => cy)
                  .map(([pid, cy]) => [pid, String(cy.cycleId)]);
        const counts = {};
        let notLocated = 0;
        let outside = 0;
        for (const [pid, cid] of picks) {
            const c = ((map.cycles || {})[pid] || {})[cid];
            if (!c) continue;
            notLocated += c.notLocated || 0;
            outside += c.outside || 0;
            for (const [name, v] of Object.entries(c.states || {})) {
                const s = (counts[name] = counts[name] || {due: 0, paid: 0});
                s.due += v.due;
                s.paid += v.paid;
            }
        }
        const located = Object.values(counts).reduce((s, v) => s + v.due, 0);
        const breaks = classBreaks(Object.values(counts).map((v) => v.due));
        const colours = stepColours(breaks.length);
        const shapes = (this.shapes ? this.shapes.shapes : []).map((sh) => {
            const v = counts[sh.name] || {due: 0, paid: 0};
            const cls = classOf(v.due, breaks);
            return {...sh, due: v.due, paid: v.paid, fill: cls < 0 ? MAP.none : colours[cls]};
        });
        const ranked = shapes.filter((s) => s.due > 0).sort((a, b) => b.due - a.due);
        return {
            ok: Boolean(map.ok),
            message: map.message,
            hasCycle: picks.length > 0,
            width: this.shapes ? this.shapes.width : MAP_W,
            height: this.shapes ? this.shapes.height : 0,
            shapes,
            hovered: shapes.find((s) => s.name === this.state.hoverState) || null,
            ranked: ranked.slice(0, 10),
            statesWith: ranked.length,
            statesTotal: shapes.length,
            located,
            total: located + notLocated + outside,
            notLocated,
            outside,
            legend: classLabels(breaks).map((label, i) => ({label, colour: colours[i]})),
            aria:
                "Map of Nigeria's states shaded by households in this payment cycle. " +
                ranked
                    .slice(0, 5)
                    .map((s) => `${s.name}: ${households(s.due)}`)
                    .join("; "),
        };
    }

    onStateHover(ev, s, located) {
        this.state.hoverState = s.name;
        this.showTip(ev, [
            s.name,
            `${households(s.due)} in this cycle`,
            s.due ? `${fmtInt(s.paid)} paid (${fmtPct((s.paid / s.due) * 100)})` : "",
            s.due && located ? `${((s.due / located) * 100).toFixed(1)}% of located` : "",
        ]);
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
        this.state.hoverState = null;
    }

    onTrendHover(ev, p) {
        this.state.focus = p.i;
        this.showTip(ev, [monLong(p.month), `${fmtNaira(p.amount)} paid`, `${fmtInt(p.paid)} households paid`]);
    }
}

registry.category("actions").add("pbms_analytics", PbmsAnalytics);
