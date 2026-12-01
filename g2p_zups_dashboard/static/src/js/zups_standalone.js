/**
 * ZUPS dashboard: standalone mode.
 * The link /zups-dashboard opens /web?zups=1. This script remembers that flag for the
 * browser tab, hides the Odoo top bar and keeps the page on the dashboard.
 * It uses its own flag (zups=1), so it does not interact with the old dashboard's ?minimal=1.
 */
(function () {
    "use strict";
    const DASHBOARD_TAG = "zups_dashboard_main";

    function run() {
        try {
            const params = new URLSearchParams(window.location.search);
            if (params.get("zups") === "1") {
                sessionStorage.setItem("o_zups_view", "1");
            } else if (params.get("zups") === "0") {
                sessionStorage.removeItem("o_zups_view");
            }
            const path = window.location.pathname;
            if (path.includes("/web/login") || path.includes("/web/signup") || path.includes("/web/reset_password")) {
                return;
            }
            if (sessionStorage.getItem("o_zups_view") === "1") {
                document.body.classList.add("o_zups_dashboard_mode");
                // Landing on the Odoo home screen: go to the dashboard instead.
                const hash = window.location.hash || "";
                if (!hash.includes("action=")) {
                    window.location.hash = "#action=" + DASHBOARD_TAG;
                }
            }
        } catch (e) {
            /* storage may be blocked: the dashboard still works from the menu */
        }
    }
    run();
    setInterval(run, 500);
})();
