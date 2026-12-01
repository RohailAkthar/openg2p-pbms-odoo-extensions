# Part of OpenG2P. See LICENSE file for full copyright and licensing details.
from odoo import http
from odoo.http import request

GROUP = "g2p_zups_dashboard.group_zups_dashboard_viewer"
ACTION = "g2p_zups_dashboard.zups_dashboard_action"


class ZupsDashboardController(http.Controller):
    """Direct link for dashboard users: /zups-dashboard

    Sends people to the login page if needed, checks they are in one of the
    dashboard groups, then opens the dashboard on its own (no Odoo top menu).
    """

    @http.route("/zups-dashboard", type="http", auth="public")
    def zups_dashboard(self, **kwargs):
        if not request.session.uid:
            return request.redirect("/web/login?redirect=/zups-dashboard")
        user = request.env.user
        if not user.has_group(GROUP):
            body = (
                "<!doctype html><meta charset='utf-8'><title>Access denied</title>"
                "<div style='font-family:sans-serif;max-width:520px;margin:15vh auto;padding:2rem;"
                "border:1px solid #e2e8f0;border-radius:10px;text-align:center'>"
                "<h2>Access denied</h2><p>You do not have access to this dashboard.</p>"
                "<p><a href='/web/session/logout?redirect=/web/login'>Sign in with another account</a></p></div>"
            )
            return request.make_response(body, headers=[("Content-Type", "text/html; charset=utf-8")], status=403)
        return request.redirect("/web?zups=1#action=%s" % ACTION)
