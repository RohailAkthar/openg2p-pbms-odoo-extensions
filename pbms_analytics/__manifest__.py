{
    "name": "PBMS Analytics",
    "category": "G2P",
    "version": "1.3.0",
    "summary": "Analytics dashboard for PBMS, visible to System Administration",
    "description": """
Leadership Analytics page in the PBMS WORKSPACE sidebar, filterable by programme: beneficiaries
enrolled, paid this cycle, paid out this year, not reached (no bank account), payments by month,
latest-cycle outcome, households due a payment by state (map), and a status line per active programme.
Digital cash payments only.

The menu and the page are limited to OpenG2P PBMS > System Administration (checked again on the
server before any figure is returned).

Live figures (models/analytics.py): programmes and enrolment counts from PBMS; cycle outcome and
monthly payments read-only from the G2P Bridge database, using the same NSIPA_BRIDGE_DB_*
connection as View Payments. Without that connection the page says payment figures are
unavailable and the PBMS figures still show. The state map takes each cycle's households from the Bridge
and their geo-coordinates from the cycle's disbursement list through the Staff Portal API
(/search_beneficiaries, which needs openg2p-bg-task-registry-adapters with household coordinates), and places
them in states with the Natural Earth borders in static/src/data/nigeria_states.json, as the NSR's own
Analytics map does. Only counts per state reach the browser. Without that connection the map says it is unavailable.
""",
    "author": "OpenG2P / Nigeria Social Protection",
    "website": "https://openg2p.org",
    "license": "LGPL-3",
    "depends": ["web", "g2p_pbms", "pbms_theme_nigeria", "pbms_rbac_nigeria"],
    "data": ["views/menu.xml"],
    "assets": {
        "web.assets_backend": [
            "pbms_analytics/static/src/scss/analytics.scss",
            "pbms_analytics/static/src/js/analytics.js",
            "pbms_analytics/static/src/xml/analytics.xml",
        ],
    },
    "application": False,
    "installable": True,
    "auto_install": False,
}
