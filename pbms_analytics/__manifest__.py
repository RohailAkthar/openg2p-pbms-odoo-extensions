{
    "name": "PBMS Analytics",
    "category": "G2P",
    "version": "1.0.0",
    "summary": "Analytics dashboard for PBMS, visible to System Administration",
    "description": """
Analytics page in the PBMS WORKSPACE sidebar: headline figures, disbursement trends,
payment outcome, beneficiaries by programme, G2P Bridge payment pipeline and batch processing.

The menu and the page are limited to OpenG2P PBMS > System Administration.
This first version shows sample data (marked "Sample data" on the page); see
static/src/js/sample_data.js. Live figures will replace it in a later version.
""",
    "author": "OpenG2P / Nigeria Social Protection",
    "website": "https://openg2p.org",
    "license": "LGPL-3",
    "depends": ["web", "g2p_pbms", "pbms_theme_nigeria", "pbms_rbac_nigeria"],
    "data": ["views/menu.xml"],
    "assets": {
        "web.assets_backend": [
            "pbms_analytics/static/src/scss/analytics.scss",
            "pbms_analytics/static/src/js/sample_data.js",
            "pbms_analytics/static/src/js/analytics.js",
            "pbms_analytics/static/src/xml/analytics.xml",
        ],
    },
    "application": False,
    "installable": True,
    "auto_install": False,
}
