# Milestone 08: the J2 dashboard journey. Every break is in the code the app serves, so each
# case must run against an app started from the broken copy on the journey's port. Deferred to
# main (see docs/promises/08.md): the journey needs the running app and the seeded fake week.
T = "tests/journeys/test_j2_dashboard.py"
A = "dashboard/app.py"; Q = "dashboard/queries.py"; ACT = "dashboard/actions.py"
N = "dashboard/templates/needs.html"; R = "dashboard/templates/residents.html"
P = "dashboard/templates/page.html"


def e(key, promise, path, old, new, k="test_success"):
    return (key, promise, f"{T} -k '{k}'", [(path, old, new)])


def sh(key, promise, cmd, k="test_reload"):
    return (key, promise, f"{T} -k '{k}'", cmd)


DROP_ACK = ("cat >> dashboard/queries.py <<'PY'\n\n_alerts = alerts\n\n\n"
            "def alerts(conn, sources):\n"
            "    return [dict(a, status=AlertStatus.OPEN) if a['status'] == AlertStatus.ACKNOWLEDGED else a\n"
            "            for a in _alerts(conn, sources)]\nPY")

CASES = [
    e("success_alerts", "The needs-a-person page lists exactly the planted alerts", Q,
      'return [a for a in alerts(conn, sources) if a["level"] in wanted]',
      'return [a for a in alerts(conn, sources) if a["level"] in wanted][1:]'),
    e("success_flags", "The needs-a-person page lists exactly the planted clinician flags", A,
      'flags = queries.new_flags(conn, sources())', 'flags = []'),
    e("success_closed", "A closed alert never shows on needs-a-person", Q,
      '"where a.data_source = any(%s) and a.status <> %s "',
      '"where a.data_source = any(%s) and (a.status <> %s or true) "'),
    e("success_urgent_order", "Urgent alerts come before same-day ones", Q,
      '"order by (a.level = %s) desc, a.created_at, a.id"',
      '"order by (a.level = %s) asc, a.created_at, a.id"'),
    e("success_flag_wording", "A clinician flag says changes in conversation and not a diagnosis", N,
      '{{ f.first_name }}: changes in conversation {{ sim(f) }}',
      '{{ f.first_name }}: early dementia {{ sim(f) }}'),
    e("success_call_link", "An alert's open-the-call link opens that alert's call page", N,
      'href="/calls/{{ a.call_id }}">open the call', 'href="/calls/{{ a.id }}">open the call'),
    e("success_residents_exact", "The residents page lists exactly the seeded residents and nothing else", Q,
      '"where r.data_source = any(%s) order by r.first_name, r.id"',
      '"where r.data_source = any(%s) and r.id <> \'fa4e0000-0000-0000-0000-00000000a004\' '
      'order by r.first_name, r.id"'),
    e("success_modes", "Each resident shows her family update mode", Q,
      '"select r.*, s.mode as family_mode from residents r "',
      '"select r.*, \'normal\' as family_mode from residents r "'),
    e("success_updates", "Each resident shows her newest family update", Q,
      '"where data_source = any(%s) order by resident_id, week_of desc"',
      '"where data_source = any(%s) order by resident_id, week_of asc"'),
    e("success_missed", "The residents page shows exactly the planted missed calls and no other call is missed", A,
      '"calls": mine, "answered": len(done),',
      '"calls": [c for c in mine if c["status"] != contract.CallStatus.MISSED], '
      '"answered": len(done),'),
    e("success_call_set", "The residents page lists exactly the calls in the database, none else", Q,
      '"select * from calls where data_source = any(%s) order by scheduled_at desc"',
      '"select * from calls where data_source = any(%s) order by scheduled_at desc limit 20"'),
    e("empty_needs", "A community with nothing to show says Nothing needs a person right now.", N,
      '{% if not alerts and not flags %}', '{% if alerts and flags %}', "test_empty"),
    e("empty_residents", "A community with no residents says No residents yet.", R,
      '{% if not rows %}', '{% if false %}', "test_empty"),
    e("error_status", "With the database down the page answers 503", A,
      'return refused(request, 503, UNREADABLE)', 'return refused(request, 500, UNREADABLE)', "test_error"),
    e("error_banner", "With the database down the page shows the error banner", A,
      '"Cannot read the database. Try again shortly."', '"Try again later."', "test_error"),
    e("error_no_stacktrace", "With the database down no stack trace, exception name or database detail shows", A,
      'return refused(request, 503, UNREADABLE)',
      'return refused(request, 503, ("Something went wrong", f"{type(error).__name__}: {error}"))',
      "test_error"),
    e("error_mode_banner", "The error page still shows the mode banner", P,
      'data-testid="mode-banner">{{ banner }}', 'data-testid="mode-banner">', "test_error"),
    e("reload_not_saved", "Acknowledging saves status acknowledged and acknowledged_by dashboard in the database", ACT,
      '[AlertStatus.ACKNOWLEDGED, STAFF, alert_id, sources, AlertStatus.OPEN]',
      '[AlertStatus.OPEN, STAFF, alert_id, sources, AlertStatus.OPEN]', "test_reload"),
    e("reload_ack_button", "An acknowledged alert offers no Acknowledge button", N,
      '{% if a.status == AlertStatus.OPEN %}', '{% if true %}', "test_reload"),
    sh("reload_drops_acknowledged", "An acknowledged alert is still acknowledged after a reload", DROP_ACK),
    e("reload_stays_listed", "An acknowledged alert stays listed on needs-a-person until it is closed", Q,
      'return [a for a in alerts(conn, sources) if a["level"] in wanted]',
      'return [a for a in alerts(conn, sources) if a["level"] in wanted '
      'and a["status"] != AlertStatus.ACKNOWLEDGED]', "test_reload"),
]
