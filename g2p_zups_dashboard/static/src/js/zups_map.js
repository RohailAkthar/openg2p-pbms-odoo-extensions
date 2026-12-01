/** @odoo-module **/
// The existing dashboard map (Leaflet + registry GeoJSON), reused as is.
// Only the label is extended: a second line (for example an amount) and a percentage.
// The original MapComponent is not patched, so the old dashboards are unaffected.
import { onWillUpdateProps } from "@odoo/owl";
import { MapComponent } from "@g2p_pbms_dashboard/components/map/map_component";

const escapeHtml = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

export class ZupsMap extends MapComponent {
    setup() {
        // The original map redraws inside its own onWillUpdateProps, while this.props
        // still holds the previous values. Hooks run in the order they are registered,
        // so this one (registered first) keeps the incoming props for the redraw.
        this._nextProps = null;
        onWillUpdateProps((nextProps) => {
            this._nextProps = nextProps;
        });
        super.setup();
    }

    get currentProps() {
        return this._nextProps || this.props;
    }

    renderDistrictLayer(code) {
        // Some regions have no district shapes in the registry. The original map then
        // draws an empty layer and fails while zooming, which stops the whole page from
        // updating. In that case stay on the region view and highlight the chosen region.
        const hasShapes = ((this.districtGeoJson && this.districtGeoJson.features) || []).some(
            (f) => f.properties && f.properties.province_code === code
        );
        if (!hasShapes) {
            this.currentLevel = "province";
            this.selectedProvinceCode = null;
            this.renderProvinceLayer();
            if (this.geoJsonLayer) {
                this.geoJsonLayer.eachLayer((layer) => {
                    const id = layer.feature && layer.feature.properties && layer.feature.properties.id;
                    if (id !== code) layer.setStyle({ fillOpacity: 0.25 });
                });
            }
            return;
        }
        super.renderDistrictLayer(code);
    }

    fitToLayer() {
        if (!this.map || !this.geoJsonLayer) return;
        const bounds = this.geoJsonLayer.getBounds();
        if (bounds && bounds.isValid()) super.fitToLayer();
    }

    computeProvinceData(mapData) {
        // Label each region with its own count (not the sum of its districts, which
        // misses people recorded without a district).
        const regionData = this.currentProps.region_data;
        if (!regionData) return super.computeProvinceData(mapData);
        const out = {};
        for (const f of (this.provinceGeoJson && this.provinceGeoJson.features) || []) {
            out[f.properties.id] = regionData[f.properties.name] || 0;
        }
        return out;
    }

    getFuzzyValue(shapeName, mapData) {
        // The original passes this.props.data (old) during an update: use the new data.
        const next = this._nextProps;
        if (next && next.data && mapData === this.props.data) {
            mapData = next.data;
        }
        return super.getFuzzyValue(shapeName, mapData);
    }

    addValueMarker(latlng, name, value, percent) {
        const p = this.currentProps;
        // extra holds numbers (for example amounts) matched to the shape name the same
        // way the counts are, and shown with the format function.
        let extra = "";
        if (p.extra && p.format) {
            extra = p.format(this.getFuzzyValue(name, p.extra));
        }
        const pct = p.show_percent && percent ? ` (${percent.toFixed(1)}%)` : "";
        const icon = L.divIcon({
            className: "o_map_text_label",
            html:
                `<span class="o_map_label_name">${escapeHtml(name)}</span>` +
                `<span class="o_map_label_value">${Number(value || 0).toLocaleString()}${pct}</span>` +
                (extra ? `<span class="o_map_label_value">${escapeHtml(extra)}</span>` : ""),
            iconSize: [0, 0],
            iconAnchor: [0, 0],
        });
        L.marker(latlng, { icon, interactive: false }).addTo(this.markerLayer);
    }
}

ZupsMap.props = {
    ...MapComponent.props,
    extra: { type: Object, optional: true },
    format: { type: Function, optional: true },
    region_data: { type: Object, optional: true },
    show_percent: { type: Boolean, optional: true },
};
