T = "tests/dash/test_12_shell.py"
A = "dashboard/app.py"; H = "dashboard/templates/page.html"
def e(key, promise, path, old, new, k):
    return (key, promise, f"{T} -k '{k}'", [(path, old, new)])
CASES = [
 e("serve", "make serve-restart starts the app", "scripts/serve.sh", "  --restart) stop ;;", "  --restart) stop; exit 0 ;;", "heading"),
 e("home200", "Home returns 200 with its heading", A, 'return page(request, "Companion calls")', 'return page(request, "Home")', "heading"),
 e("route_needs", "The needs-a-person page", A, 'return page(request, "Needs a person")', 'return page(request, "Alerts")', "heading"),
 e("route_residents", "The residents page", A, '@app.get("/residents")', '@app.get("/people")', "heading"),
 e("route_call", "The call detail page", A, 'return page(request, "Call detail")', 'return page(request, "Call")', "heading"),
 e("call_404", "An unknown call is 404", A, "                raise HTTPException(404)", "                pass", "unknown_call"),
 e("banner_text", "The banner reads exactly FAKE DATA", A, 'contract.DataSource.FAKE: "FAKE DATA"', 'contract.DataSource.FAKE: "TEST DATA"', "heading"),
 e("banner_red", "The fake banner is red", H, ".fake { background: #c62828; }", ".fake { background: #1565c0; }", "heading"),
 e("banner_sticky", "The banner stays visible after scrolling", H, "position: sticky; ", "", "heading"),
 e("banner_opacity", "The banner is not see-through", H, ".banner { ", ".banner { opacity: 0.3; ", "heading"),
 e("banner_text_white", "The banner is readable", H, "font-weight: 700; color: #fff;", "font-weight: 700; color: #c62828;", "heading"),
 e("banner_cover", "Nothing covers the banner", H, "<main>", '<div style="position:fixed;top:0;left:0;right:0;height:60px;background:#fff;z-index:99"></div><main>', "heading"),
 e("db_name", "The banner shows the database name", H, "{{ db }}", "", "heading"),
 e("sim_amber", "Sim is amber SIMULATED", H, ".sim { background: #b26a00; }", ".sim { background: #2e7d32; }", "follow_the_mode"),
 e("live_green", "Live is green LIVE", A, 'contract.DataSource.LIVE: "LIVE"', 'contract.DataSource.LIVE: "SIMULATED"', "follow_the_mode"),
 e("health_sha", "/health gives the build's sha", A, '"git_sha": sha,', '"git_sha": "abc",', "health"),
 e("health_mode", "/health gives the data mode", A, '"data_mode": str(mode),\n', '"data_mode": "fake",\n', "follow_the_mode"),
 e("health_schema", "/health gives the schema version", A, '"schema_version": contract.SCHEMA_VERSION}', '"schema_version": 0}', "health"),
 e("sha_at_start", "The sha is read once, at start-up", A, '        return {"git_sha": sha, ', '        return {"git_sha": subprocess.run(["git", "rev-parse", "HEAD"], cwd=contract.ROOT, capture_output=True, text=True).stdout.strip(), ', "stale"),
 e("doctor_fresh", "doctor.py passes a fresh app and fails a stale one", "scripts/doctor.py", 'health.get("git_sha") == sha)', "True)", "doctor"),
 e("doctor_mode", "doctor.py checks the data mode", "scripts/doctor.py", 'health.get("data_mode") == mode)', "True)", "doctor or follow"),
 e("doctor_schema", "doctor.py checks the schema version", "scripts/doctor.py", 'health.get("schema_version") == contract.SCHEMA_VERSION)', "True)", "doctor or follow"),
 e("startup_guard", "The app refuses the wrong database", A, "    contract.assert_data_mode()  # first", "    contract.data_mode()  # first", "wrong_database"),
 e("local_only", "The dashboard listens on this Mac only", A, '"127.0.0.1"', '"0.0.0.0"', "heading or health"),
]
