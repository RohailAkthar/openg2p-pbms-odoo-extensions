# ZUPS Pension Dashboard (`g2p_zups_dashboard`)

One dashboard with two tabs:

* **Pensioner Registry** – read from the Social Registry database only.
* **Beneficiaries** – enrolment and payment data from the PBMS databases, joined to the
  Social Registry by `pensioner_id` for gender, age, region and district.

## Safe by design
* New module. It does **not** change `g2p_pbms_dashboard` or the registry dashboard. It only
  `depends` on `g2p_pbms_dashboard` to reuse its map component and its database settings.
* Read only. Connections are opened read-only (`SET SESSION ... READ ONLY`) with a 15 second
  statement timeout, and are always closed. Nothing is written to any table.
* Uses the same database settings as the existing PBMS dashboard
  (Settings > G2P Dashboard Settings). No new credentials.
* One new group, assigned to nobody on install: `ZUPS Dashboard Viewer` (both tabs).
  Add it to a few users first. Remove access by removing the group.
* Uninstalling the module removes the menu, groups and code. No data to restore.

## Settings
* `g2p_zups_dashboard.usd_rate` (System Parameters): starting USD rate, default 2600 TSh.
  The user can still type another rate on the page.

## Definitions
* Pensioner Registry: individual registrants, not groups. Active = not archived. Suspending, marking deceased or
  inactive archives the record in this registry, so archived records with those statuses are counted in their tiles.
  Status values: Active, Suspended, Deceased, Inactive.
* Amounts: the entitlement value of the program's benefit code (PBMS stores it as {"<benefit code id>": 50000.0}).
  With no program chosen, the benefit codes of all programs are used. A person in several lists counts once.
* Beneficiaries, no month chosen: registrants in approved final enrolment lists.
* Beneficiaries, month chosen: registrants in the disbursement lists of that disbursement cycle,
  with payment totals for that cycle only.
* Age is calculated from the birth date in the database. Ages under 70 have their own group.

## Check on staging before production
1. Pensioner Registry total equals the total on the existing registry dashboard (33,565 on the
   screenshots) and the four status tiles add up to it.
2. Beneficiaries total, total disbursed and budget equal the existing PBMS dashboard.
3. Region and gender counts match the existing dashboards.
4. Pick a month: confirm the numbers look right for that cycle (not tested without real data).
5. Open both old dashboards: they must be unchanged.
