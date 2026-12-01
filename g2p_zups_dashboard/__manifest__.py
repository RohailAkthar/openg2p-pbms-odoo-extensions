{
    "name": "ZUPS Pension Dashboard",
    "summary": "Single dashboard: Pensioner Registry (Social Registry) and Beneficiaries (PBMS).",
    "version": "17.0.1.0.0",
    "category": "OpenG2P",
    "description": "One dashboard with two tabs: Pensioner Registry (Social Registry) and Beneficiaries (PBMS). Read-only. See README.md for details.",
    "depends": ["web", "g2p_pbms", "g2p_pbms_dashboard"],
    "data": [
        "security/zups_dashboard_security.xml",
        "security/ir.model.access.csv",
        "views/dashboard_menu.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "g2p_zups_dashboard/static/src/css/zups_dashboard.css",
            "g2p_zups_dashboard/static/src/js/zups_standalone.js",
            "g2p_zups_dashboard/static/src/js/zups_map.js",
            "g2p_zups_dashboard/static/src/js/zups_dashboard.js",
            "g2p_zups_dashboard/static/src/xml/zups_dashboard.xml",
        ],
    },
    "installable": True,
    "application": False,
    "license": "LGPL-3",
}
