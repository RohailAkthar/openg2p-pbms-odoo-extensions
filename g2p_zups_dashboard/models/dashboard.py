# Part of OpenG2P. See LICENSE file for full copyright and licensing details.
"""Backend for the combined ZUPS dashboard.

Two views of the data:

* Pensioner Registry: counts straight from the Social Registry database.
* Beneficiaries: enrolment and payment data from the PBMS databases, joined to
  the Social Registry (by pensioner_id) for gender, age, region and district.

Safety rules for this module:
* It only reads. Every external connection is opened read-only and with a
  statement timeout, and is always closed.
* It reuses the database settings of ``g2p_pbms_dashboard`` (through that
  module's own connection helpers), and does not change that module.
"""
import json
import logging

from odoo import _, api, models
from odoo.exceptions import AccessError

_logger = logging.getLogger(__name__)

# One group covers both tabs.
REGISTRY_GROUP = "g2p_zups_dashboard.group_zups_dashboard_viewer"
BENEFICIARY_GROUP = "g2p_zups_dashboard.group_zups_dashboard_viewer"
STATEMENT_TIMEOUT_MS = 15000
DEFAULT_USD_RATE = 2600

# Zanzibar regions, by the codes used in the map shapes of the registry.
ZANZIBAR_CODES = ("TZ06", "TZ07", "TZ10", "TZ11", "TZ15")

AGE_BUCKETS = ["u70", "70-75", "76-80", "81-85", "86-90", "91-95", "96-100", "101+", "unknown"]
STATUSES = ["active", "suspended", "deceased", "inactive"]


def _txt(value):
    """Region and district names can come back as a translation dict."""
    if isinstance(value, dict):
        return value.get("en_US") or next(iter(value.values()), "") or ""
    return value or ""


def _age_bucket(age):
    if age is None:
        return "unknown"
    if age < 70:
        return "u70"
    if age <= 75:
        return "70-75"
    if age <= 80:
        return "76-80"
    if age <= 85:
        return "81-85"
    if age <= 90:
        return "86-90"
    if age <= 95:
        return "91-95"
    if age <= 100:
        return "96-100"
    return "101+"


def _gender_key(value):
    value = (value or "").strip().lower()
    return value if value in ("male", "female") else "unknown"


class ZupsDashboardLogic(models.Model):
    _name = "g2p.zups.dashboard.logic"
    _description = "ZUPS Dashboard Logic"

    # ------------------------------------------------------------------
    # Access and connections
    # ------------------------------------------------------------------
    def _has_group(self, xmlid):
        return self.env.user.has_group(xmlid)

    def _require(self, xmlid):
        if not self._has_group(xmlid):
            raise AccessError(_("You do not have access to this part of the dashboard."))

    def _harden(self, conn):
        """Make a borrowed connection read-only with a statement timeout."""
        conn.set_session(readonly=True)
        cur = conn.cursor()
        cur.execute("SET statement_timeout = %d" % STATEMENT_TIMEOUT_MS)
        cur.close()
        return conn

    def _sr_conn(self):
        conn = self.env["g2p.pbms.dashboard.logic"]._get_sr_db_conn()
        return self._harden(conn) if conn else None

    def _bg_conn(self):
        conn = self.env["g2p.pbms.dashboard.logic"]._get_bg_task_db_conn()
        return self._harden(conn) if conn else None

    # ------------------------------------------------------------------
    # Start-up data (called once)
    # ------------------------------------------------------------------
    @api.model
    def get_init(self):
        can_registry = self._has_group(REGISTRY_GROUP)
        can_beneficiary = self._has_group(BENEFICIARY_GROUP)
        if not (can_registry or can_beneficiary):
            raise AccessError(_("You do not have access to this dashboard."))

        get_param = self.env["ir.config_parameter"].sudo().get_param
        try:
            usd_rate = float(get_param("g2p_zups_dashboard.usd_rate", DEFAULT_USD_RATE))
        except (TypeError, ValueError):
            usd_rate = DEFAULT_USD_RATE

        result = {
            "can_registry": can_registry,
            "can_beneficiary": can_beneficiary,
            "usd_rate": usd_rate,
            "programs": [],
            "cycles": [],
            "regions": [],
            "districts": [],
            "sr_connected": False,
        }

        if can_beneficiary:
            # Each list is read on its own: if one fails (for example a field
            # that does not exist in this version), the rest of the dashboard,
            # including the Pensioner Registry tab, still works.
            try:
                programs = self.env["g2p.program.definition"].sudo().search_read(
                    [], ["id", "program_mnemonic"], order="program_mnemonic"
                )
                result["programs"] = [{"id": p["id"], "name": p["program_mnemonic"]} for p in programs]
            except Exception:
                _logger.exception("ZUPS dashboard: could not read programs")
            try:
                cycles = self.env["g2p.disbursement.cycle"].sudo().search_read(
                    [],
                    ["id", "cycle_mnemonic", "disbursement_schedule_date", "program_id"],
                    order="disbursement_schedule_date desc, id desc",
                    limit=60,
                )
                result["cycles"] = [
                    {
                        "id": c["id"],
                        "name": c["cycle_mnemonic"],
                        "date": str(c["disbursement_schedule_date"] or ""),
                        "program_id": c["program_id"][0] if c["program_id"] else False,
                    }
                    for c in cycles
                ]
            except Exception:
                _logger.exception("ZUPS dashboard: could not read disbursement cycles")

        conn = self._sr_conn()
        if conn:
            try:
                helper = self.env["g2p.pbms.dashboard.logic"]
                cur = conn.cursor()
                # The registry's own region code (for example kaskazini_pemba) is not the
                # code the map shapes use (TZ06 ...). The map code is read from the shape.
                cur.execute("SELECT code, name, geojson_feature FROM g2p_region ORDER BY name")
                regions = []
                for code, name, raw in cur.fetchall():
                    feature = helper._parse_geojson_feature(raw)
                    map_id = ((feature or {}).get("properties") or {}).get("id")
                    regions.append({"code": code, "name": _txt(name), "map_id": map_id or code})
                zanzibar = [r for r in regions if r["map_id"] in ZANZIBAR_CODES]
                result["regions"] = zanzibar or regions
                keep = {r["code"] for r in result["regions"]}
                cur.execute(
                    """
                    SELECT d.code, d.name, r.code
                    FROM g2p_district d
                    JOIN g2p_region r ON d.province_id = r.id
                    ORDER BY d.name
                    """
                )
                result["districts"] = [
                    {"code": c, "name": _txt(n), "region_code": rc}
                    for c, n, rc in cur.fetchall()
                    if rc in keep
                ]
                result["sr_connected"] = True
            except Exception:
                _logger.exception("ZUPS dashboard: could not read regions and districts")
            finally:
                conn.close()
        return result

    @api.model
    def get_map_geojson(self):
        """Map shapes from the registry, the same ones the existing dashboards use."""
        if not (self._has_group(REGISTRY_GROUP) or self._has_group(BENEFICIARY_GROUP)):
            raise AccessError(_("You do not have access to this dashboard."))
        empty = {
            "provinces": {"type": "FeatureCollection", "features": []},
            "districts": {"type": "FeatureCollection", "features": []},
        }
        conn = self._sr_conn()
        if not conn:
            return empty
        helper = self.env["g2p.pbms.dashboard.logic"]
        try:
            cur = conn.cursor()
            cur.execute("SELECT code, name, geojson_feature FROM g2p_region WHERE geojson_feature IS NOT NULL")
            map_id_by_region = {}  # registry region code -> map shape id (TZ06 ...)
            for code, name, raw in cur.fetchall():
                feature = helper._parse_geojson_feature(raw)
                if feature:
                    props = feature.get("properties") or {}
                    props.setdefault("id", code or _txt(name))
                    props.setdefault("name", _txt(name))
                    feature["properties"] = props
                    map_id_by_region[code] = props["id"]
                    if props["id"] in ZANZIBAR_CODES:
                        empty["provinces"]["features"].append(feature)
            cur.execute(
                """
                SELECT d.code, d.name, d.geojson_feature, r.code
                FROM g2p_district d
                LEFT JOIN g2p_region r ON d.province_id = r.id
                WHERE d.geojson_feature IS NOT NULL
                """
            )
            for code, name, raw, region_code in cur.fetchall():
                feature = helper._parse_geojson_feature(raw)
                if feature:
                    props = feature.get("properties") or {}
                    props.setdefault("id", code or _txt(name))
                    props.setdefault("shapeName", _txt(name))
                    # Use the map's region id, also when the shape itself does not carry it.
                    props["province_code"] = map_id_by_region.get(region_code) or props.get("province_code") or region_code
                    feature["properties"] = props
                    if props["province_code"] in ZANZIBAR_CODES:
                        empty["districts"]["features"].append(feature)
        except Exception:
            _logger.exception("ZUPS dashboard: could not read map shapes")
        finally:
            conn.close()
        return empty

    # ------------------------------------------------------------------
    # Pensioner Registry (Social Registry database only)
    # ------------------------------------------------------------------
    @api.model
    def get_registry_data(self, filters=None):
        self._require(REGISTRY_GROUP)
        filters = filters or {}
        result = {
            "ok": False,
            "total": 0,
            "status": {s: 0 for s in STATUSES},
            "age": {},
            "gender": {},
            "region": {},
            "map_data": {},
        }
        conn = self._sr_conn()
        if not conn:
            return result
        try:
            cur = conn.cursor()
            # Individual registrants (not groups). In this registry, suspending, marking
            # deceased or marking inactive also ARCHIVES the record (active = false), so
            # archived records with one of those statuses are included, otherwise those
            # tiles would always be 0. Archived records with status "active" (removed by
            # imports or draft clean-up) are not pensioners and stay out.
            # One grouped query; every filter is then applied here, so filters can be
            # combined freely.
            cur.execute(
                """
                SELECT
                    COALESCE(NULLIF(p.status, ''), 'active') AS status,
                    LOWER(COALESCE(p.gender, '')) AS gender,
                    CASE WHEN p.birthdate IS NULL THEN NULL
                         ELSE EXTRACT(YEAR FROM age(current_date, p.birthdate))::int END AS age_val,
                    COALESCE(r.name, 'Unknown') AS region_name,
                    COALESCE(d.name, 'Unknown') AS district_name,
                    COUNT(*) AS n
                FROM res_partner p
                LEFT JOIN g2p_region r ON p.region = r.id
                LEFT JOIN g2p_district d ON p.district = d.id
                WHERE p.is_registrant = TRUE
                  AND COALESCE(p.is_group, FALSE) = FALSE
                  AND (p.active = TRUE
                       OR LOWER(COALESCE(NULLIF(p.status, ''), 'active')) IN ('suspended', 'deceased', 'inactive'))
                GROUP BY 1, 2, 3, 4, 5
                """
            )
            rows = cur.fetchall()
        except Exception:
            _logger.exception("ZUPS dashboard: registry query failed")
            return result
        finally:
            conn.close()

        f_region = filters.get("region")
        f_district = filters.get("district")
        f_gender = (filters.get("gender") or "").lower()
        f_age = filters.get("age_bucket")
        f_status = (filters.get("status") or "").lower()

        age = {b: 0 for b in AGE_BUCKETS}
        gender = {"male": 0, "female": 0, "unknown": 0}
        region = {}
        districts = {}
        status_counts = {s: 0 for s in STATUSES}
        total = 0

        for status, g, age_val, region_name, district_name, n in rows:
            status = (status or "active").lower()
            region_name = _txt(region_name)
            district_name = _txt(district_name)
            gk = _gender_key(g)
            bucket = _age_bucket(age_val)
            if f_region and region_name != f_region:
                continue
            if f_district and district_name != f_district:
                continue
            if f_gender and gk != f_gender:
                continue
            if f_age and bucket != f_age:
                continue
            # The status tiles ignore the status filter so they always show the split.
            status_counts[status] = status_counts.get(status, 0) + n
            if f_status and status != f_status:
                continue
            total += n
            age[bucket] += n
            gender[gk] += n
            region[region_name] = region.get(region_name, 0) + n
            districts[district_name] = districts.get(district_name, 0) + n

        result.update(
            ok=True,
            total=total,
            status=status_counts,
            age={k: v for k, v in age.items() if v},
            gender=gender,
            region=region,
            map_data=districts,
        )
        return result

    # ------------------------------------------------------------------
    # Beneficiaries (PBMS databases + registry demographics)
    # ------------------------------------------------------------------
    def _benefit_code_keys(self, program_id):
        """Entitlement keys that hold the money: the benefit code ids of the program
        (or of every program when none is chosen), written as plain numbers ("2").
        In the PBMS data the entitlement looks like {"2": 50000.0}."""
        domain = [("program_id", "=", program_id)] if program_id else []
        codes = self.env["g2p.program.benefit.codes"].sudo().search(domain)
        return sorted({str(c.benefit_code_id.id) for c in codes if c.benefit_code_id})

    def _amounts_by_registrant(self, bg_cur, list_uuids, keys):
        """registrant_id -> amount, for the given beneficiary lists.

        The amount is the sum of the entitlement values under the given benefit code keys.
        A person who is in several of the lists counts once, with the largest amount
        (the lists describe the same monthly entitlement, they are not extra payments)."""
        amounts = {}
        if not list_uuids:
            return amounts
        marks = ",".join(["%s"] * len(list_uuids))
        sql = (
            "SELECT elem->>'registrant_id', COALESCE(("
            "  SELECT SUM(kv.value::float8) "
            "  FROM jsonb_each_text(CASE WHEN jsonb_typeof(elem->'entitlement') = 'object' "
            "                            THEN elem->'entitlement' ELSE '{}'::jsonb END) AS kv "
            "  WHERE kv.key = ANY(%s) AND kv.value ~ '^[0-9]+(\\.[0-9]+)?$'"
            "), 0.0) "
            "FROM beneficiary_list_details, "
            "LATERAL jsonb_array_elements(registrant_details::jsonb) AS elem "
            "WHERE beneficiary_list_id IN (" + marks + ")"
        )
        bg_cur.execute(sql, [list(keys or [])] + list(list_uuids))
        for rid, amt in bg_cur.fetchall():
            if rid:
                amounts[rid] = max(amounts.get(rid, 0.0), amt or 0.0)
        return amounts

    @api.model
    def get_beneficiary_data(self, filters=None):
        self._require(BENEFICIARY_GROUP)
        filters = filters or {}
        program_id = int(filters["program_id"]) if filters.get("program_id") else None
        cycle_id = int(filters["cycle_id"]) if filters.get("cycle_id") else None

        result = {
            "ok": False,
            "kpi": {"total_enrolled": 0, "total_disbursed": 0.0, "total_budget": 0.0},
            "age": {},
            "gender": {},
            "region": {},
            "map_count": {},
            "map_amount": {},
        }
        bg_conn = self._bg_conn()
        if not bg_conn:
            return result
        sr_conn = None
        try:
            BeneficiaryList = self.env["g2p.beneficiary.list"].sudo()
            benefit_keys = self._benefit_code_keys(program_id)

            # Lists that define "enrolled" (and their amounts).
            # No month chosen: approved enrolment lists, as in the existing dashboard.
            # Month (disbursement cycle) chosen: that cycle's disbursement lists.
            if cycle_id:
                domain = [("list_stage", "=", "disbursement"), ("disbursement_cycle_id", "=", cycle_id)]
            else:
                domain = [
                    ("list_stage", "=", "enrollment"),
                    ("list_workflow_status", "=", "approved_final_enrolment"),
                ]
            if program_id:
                domain.append(("program_id", "=", program_id))
            lists = BeneficiaryList.search(domain)
            list_uuids = lists.mapped("beneficiary_list_id")

            bg_cur = bg_conn.cursor()
            amounts = self._amounts_by_registrant(bg_cur, list_uuids, benefit_keys)

            # Payment totals (all batches, or only those of the chosen month/program).
            batch_filter, batch_params = "", []
            if cycle_id or program_id:
                disb_lists = lists if cycle_id else BeneficiaryList.search(
                    [("program_id", "=", program_id), ("list_stage", "=", "disbursement")]
                )
                disb_uuids = disb_lists.mapped("beneficiary_list_id")
                if disb_uuids:
                    batch_filter = "AND beneficiary_list_id IN (%s)" % ",".join(["%s"] * len(disb_uuids))
                    batch_params = list(disb_uuids)
                else:
                    batch_filter = "AND 1=0"
            bg_cur.execute(
                "SELECT SUM(total_disbursement_quantity) FROM disbursement_batch "
                "WHERE disbursement_status = 'complete' " + batch_filter,
                batch_params,
            )
            result["kpi"]["total_disbursed"] = float(bg_cur.fetchone()[0] or 0)
            bg_cur.execute(
                "SELECT SUM(total_disbursement_quantity) FROM disbursement_batch WHERE 1=1 " + batch_filter,
                batch_params,
            )
            result["kpi"]["total_budget"] = float(bg_cur.fetchone()[0] or 0)
            bg_conn.rollback()

            enrolled_ids = list(amounts.keys())
            result["kpi"]["total_enrolled"] = len(enrolled_ids)
            result["ok"] = True
            if not enrolled_ids:
                return result

            # Demographics from the registry, by pensioner_id.
            sr_conn = self._sr_conn()
            if not sr_conn:
                return result
            sr_cur = sr_conn.cursor()
            sr_cur.execute(
                """
                SELECT p.pensioner_id,
                       p.gender,
                       CASE WHEN p.birthdate IS NULL THEN NULL
                            ELSE EXTRACT(YEAR FROM age(current_date, p.birthdate))::int END,
                       COALESCE(r.name, 'Unknown'),
                       COALESCE(d.name, 'Unknown')
                FROM res_partner p
                LEFT JOIN g2p_region r ON p.region = r.id
                LEFT JOIN g2p_district d ON p.district = d.id
                WHERE p.pensioner_id = ANY(%s)
                """,
                [enrolled_ids],
            )
            rows = sr_cur.fetchall()
        except Exception:
            _logger.exception("ZUPS dashboard: beneficiary query failed")
            result["ok"] = False
            return result
        finally:
            bg_conn.close()
            if sr_conn:
                sr_conn.close()

        f_region = filters.get("region")
        f_district = filters.get("district")
        f_gender = (filters.get("gender") or "").lower()
        f_age = filters.get("age_bucket")

        age = {b: 0 for b in AGE_BUCKETS}
        gender = {"male": 0, "female": 0, "unknown": 0}
        region = {}
        map_count, map_amount = {}, {}
        seen = set()

        for rid, g, age_val, region_name, district_name in rows:
            if rid in seen:  # one row per registrant, as in the existing dashboard
                continue
            seen.add(rid)
            region_name = _txt(region_name)
            district_name = _txt(district_name)
            gk = _gender_key(g)
            bucket = _age_bucket(age_val)
            if f_region and region_name != f_region:
                continue
            if f_district and district_name != f_district:
                continue
            if f_gender and gk != f_gender:
                continue
            if f_age and bucket != f_age:
                continue
            amt = amounts.get(rid, 0.0)
            age[bucket] += 1
            gender[gk] += 1
            slot = region.setdefault(region_name, {"count": 0, "amount": 0.0})
            slot["count"] += 1
            slot["amount"] += amt
            map_count[district_name] = map_count.get(district_name, 0) + 1
            map_amount[district_name] = map_amount.get(district_name, 0.0) + amt

        result["kpi"]["total_enrolled"] = sum(v["count"] for v in region.values())
        result.update(
            age={k: v for k, v in age.items() if v},
            gender=gender,
            region=region,
            map_count=map_count,
            map_amount=map_amount,
        )
        return result
