{
    "name": "PBMS Role-Based Access (Nigeria)",
    "category": "G2P",
    "version": "1.0.2",
    "summary": "NSIPA personas (System Administration, Program Manager, Finance officer) and simplified user access management",
    "description": """
Role-based access for the NSIPA PBMS:

* System Administration (new role): views Programs, Enrolment Cycles and Disbursement Cycles
  read-only and runs the ADMINISTRATION sidebar section (User Access Settings, Developer Apps,
  General Settings). It grants Odoo administrator (Settings) rights so those pages open.
* Program Manager (OpenG2P "Program Super Administration", relabelled): creates programs,
  enrolment and disbursement; no ADMINISTRATION section, no Odoo admin rights, no approvals.
* Finance officer: Disbursement Stage 1 approves disbursement lists (unchanged OpenG2P role).
* A user's Access Rights tab shows only the OpenG2P PBMS and OpenG2P Documents Module roles,
  with or without debug mode.
* "New user" opens a compact pop-up (Name, Email, Administration).
* The three ADMINISTRATION pages use the PBMS look (page header, cards, settings rows).
""",
    "author": "OpenG2P / Nigeria Social Protection",
    "website": "https://openg2p.org",
    "license": "LGPL-3",
    "depends": [
        "base",
        "base_setup",
        "web",
        "g2p_pbms",
        "g2p_documents",
        "auth_totp",
        "pbms_theme_nigeria",
    ],
    "data": [
        "security/groups.xml",
        "security/rules.xml",
        "security/ir.model.access.csv",
        "views/res_users_views.xml",
        "views/role_menus.xml",
        "data/role_resync.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "pbms_rbac_nigeria/static/src/js/admin_sidebar.js",
            "pbms_rbac_nigeria/static/src/xml/admin_sidebar.xml",
            "pbms_rbac_nigeria/static/src/scss/admin_sidebar.scss",
            "pbms_rbac_nigeria/static/src/js/admin_pages.js",
            "pbms_rbac_nigeria/static/src/xml/admin_pages.xml",
            "pbms_rbac_nigeria/static/src/scss/admin_pages.scss",
            "pbms_rbac_nigeria/static/src/scss/user_access.scss",
            "pbms_rbac_nigeria/static/src/js/cycle_buttons.js",
            "pbms_rbac_nigeria/static/src/xml/cycle_buttons.xml",
            "pbms_rbac_nigeria/static/src/scss/role_columns.scss",
        ],
    },
    "application": False,
    "installable": True,
    "auto_install": False,
}
