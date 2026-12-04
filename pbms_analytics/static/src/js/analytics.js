/** @odoo-module **/
import {Component, onWillStart, useState} from "@odoo/owl";
import {registry} from "@web/core/registry";
import {useService} from "@web/core/utils/hooks";
import {SAMPLE} from "./sample_data";

// Palette shared with the NSIPA / MBR analytics look.
const C = {
    green: "#3b8758",
    dark: "#22503a",
    orange: "#cc8431",
    red: "#b5523b",
    track: "#e6ece6",
    tint: "#eef3ee",
    empty: "#f3f4f0",
    text: "#1f2a24",
};
// Only Program Super Administration may see this page (the menu is limited to the same group).
const ACCESS_GROUP = "g2p_pbms.group_program_super_administration";
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const fmtInt = (v) => Math.round(+v || 0).toLocaleString("en-US");
const fmtPct = (v) => (Math.round(v * 10) / 10).toFixed(1) + "%";
const fmtNaira = (v) => {
    const a = Math.abs(v);
    if (a >= 1e12) return "₦" + (v / 1e12).toFixed(2) + "trn";
    if (a >= 1e9) return "₦" + (v / 1e9).toFixed(1) + "bn";
    if (a >= 1e6) return "₦" + (v / 1e6).toFixed(1) + "m";
    return "₦" + fmtInt(v);
};
const fmtNairaAxis = (v) => (v === 0 ? "0" : "₦" + +(v / 1e9).toFixed(1) + "bn");
const monShort = (m) => MONTHS[parseInt(m.slice(5, 7), 10) - 1];
const monLong = (m) => (m ? `${monShort(m)} ${m.slice(0, 4)}` : "—");

// A rounded axis maximum and step, e.g. 59bn -> 60bn in steps of 20bn.
function niceScale(max, steps = 3) {
    if (!max) return {max: 1, step: 1};
    const raw = max / steps;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw);
    return {max: Math.ceil(max / step) * step, step};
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

function mix(a, b, t) {
    const h = (s) => [1, 3, 5].map((i) => parseInt(s.slice(i, i + 2), 16));
    const [ca, cb] = [h(a), h(b)];
    return `rgb(${ca.map((v, i) => Math.round(v + (cb[i] - v) * t)).join(",")})`;
}

export class PbmsAnalytics extends Component {
    static template = "pbms_analytics.Dashboard";
    static props = ["*"];

    setup() {
        this.data = SAMPLE;
        this.C = C;
        this.fmt = {int: fmtInt, pct: fmtPct, naira: fmtNaira, month: monLong};
        this.state = useState({tip: null, focus: null, allowed: false});
        const user = useService("user");
        onWillStart(async () => {
            this.state.allowed = await user.hasGroup(ACCESS_GROUP);
        });
    }

    // ---- Headline figures ----
    get months() {
        return [...this.data.monthly].sort((a, b) => (a.month < b.month ? -1 : 1));
    }

    get kpis() {
        const active = this.data.programs.filter((p) => p.status === "ACTIVE");
        const pl = this.data.pipeline;
        const months = this.months;
        return {
            active: active.length,
            enrolled: active.reduce((s, p) => s + p.enrolled, 0),
            ytd: months.reduce((s, r) => s + r.amount, 0),
            reconciledPct: pl.shipped ? (pl.reconciled / pl.shipped) * 100 : null,
            lastMonth: months.length ? months[months.length - 1].month : null,
        };
    }

    // ---- Disbursement trends: area chart ----
    get trend() {
        const W = 720, H = 300, L = 62, R = 44, T = 28, B = 32;
        const rows = this.months;
        const {max, step} = niceScale(Math.max(...rows.map((r) => r.amount), 0));
        const n = rows.length;
        const x = (i) => (n > 1 ? L + (i * (W - L - R)) / (n - 1) : (L + W - R) / 2);
        const y = (v) => H - B - (v / max) * (H - B - T);
        const points = rows.map((r, i) => ({...r, i, x: x(i), y: y(r.amount), label: monShort(r.month)}));
        const line = points.map((p, i) => `${i ? "L" : "M"}${p.x},${p.y}`).join("");
        const area = points.length ? `${line}L${points[n - 1].x},${y(0)}L${points[0].x},${y(0)}Z` : "";
        const ticks = [];
        for (let v = 0; v <= max + 1; v += step) {
            ticks.push({v, y: y(v), label: fmtNairaAxis(v)});
        }
        const colW = n > 1 ? (W - L - R) / (n - 1) : W - L - R;
        return {W, H, L, R, B, points, line, area, ticks, colW, last: points[n - 1]};
    }

    // ---- Payment outcome: donut ----
    get outcome() {
        const pl = this.data.pipeline;
        const inProgress = Math.max(0, pl.shipped - pl.reconciled - pl.reversed);
        const rows = [
            {label: "Reconciled", value: pl.reconciled, color: C.green},
            {label: "In progress", value: inProgress, color: C.orange},
            {label: "Reversed", value: pl.reversed, color: C.red},
        ].filter((r) => r.value > 0);
        const total = rows.reduce((s, r) => s + r.value, 0);
        const S = 220, R = S / 2, pad = 0.012;
        let a = 0;
        for (const r of rows) {
            r.pct = total ? (r.value / total) * 100 : 0;
            const a1 = a + (total ? (r.value / total) * 2 * Math.PI : 0);
            r.d = arcPath(R, R, R * 0.7, R - 2, a + pad, Math.max(a + pad, a1 - pad));
            a = a1;
        }
        const rec = rows.find((r) => r.label === "Reconciled");
        return {S, R, rows, centre: rec ? fmtPct(rec.pct) : "—"};
    }

    // ---- Beneficiaries by programme: horizontal bars ----
    get programmes() {
        const rows = this.data.programs.filter((p) => p.enrolled > 0).sort((a, b) => b.enrolled - a.enrolled);
        const max = Math.max(...rows.map((r) => r.enrolled), 1);
        return rows.map((r) => ({
            ...r,
            width: (r.enrolled / max) * 100,
            color: r.benefit === "Cash" ? C.green : C.orange,
        }));
    }

    // ---- Payment pipeline: rings, share of declared ----
    get rings() {
        const pl = this.data.pipeline;
        const r = 48, circ = 2 * Math.PI * r;
        return [
            {label: "Received by G2P Bridge", value: pl.received},
            {label: "Shipped to sponsor bank", value: pl.shipped},
            {label: "Reconciled (paid)", value: pl.reconciled},
            {label: "Reversed by bank", value: pl.reversed, bad: true},
        ].map((s) => {
            const p = pl.declared ? Math.min(1, s.value / pl.declared) : 0;
            return {...s, pct: p * 100, r, dash: `${p * circ} ${circ}`, color: s.bad ? C.red : C.green};
        });
    }

    // ---- Batch processing: heatmap ----
    get heat() {
        const cols = [
            {key: "success", label: "Succeeded", color: C.green},
            {key: "pending", label: "Pending", color: C.orange},
            {key: "failed", label: "Failed", color: C.red},
        ];
        for (const c of cols) {
            c.max = Math.max(...this.data.batch.map((r) => r[c.key]), 1);
        }
        const rows = this.data.batch.map((r) => ({
            process: r.process,
            cells: cols.map((c) => {
                const v = r[c.key];
                const t = v / c.max;
                return {
                    key: c.key,
                    label: c.label,
                    value: v,
                    bg: v ? mix(C.tint, c.color, 0.2 + 0.8 * t) : C.empty,
                    fg: v && t > 0.5 ? "#ffffff" : C.text,
                };
            }),
        }));
        return {cols, rows};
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
        this.showTip(ev, [monLong(p.month), `${fmtNaira(p.amount)} disbursed`, `${fmtInt(p.paid)} beneficiaries paid`]);
    }
}

registry.category("actions").add("pbms_analytics", PbmsAnalytics);
