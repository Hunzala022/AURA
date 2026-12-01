import sys
sys.path.insert(0, r"D:\AURA 1.0\backend")
from core.planning_proposal import direct_search_save_plan

cases = [
    # (prompt, expected: None => should NOT route; else (query, path))
    (
        "aaj Python 3.13 ke latest security fixes web par search karo aur ek short "
        "Roman Urdu summary d:/AURA 1.0/scratch/morning_brief.txt mein save kar do",
        ("aaj Python 3.13 ke latest security fixes", "d:/AURA 1.0/scratch/morning_brief.txt"),
    ),
    ("Search directory d:/AURA 1.0/backend/core for ProactiveCompanion", None),
    ("Open notepad and type hello", None),
    ("Search Playwright stealth on DuckDuckGo", None),
    ("Research top 5 Python 3.13 security updates from official sources and "
     "save a summary to C:/scratch/research.txt",
     ("top 5 Python 3.13 security updates from official sources", "C:/scratch/research.txt")),
    ("web par search karo latest AI news aur results file mein rakho", None),
]

all_ok = True
for i, (prompt, expected) in enumerate(cases, 1):
    try:
        plan = direct_search_save_plan(prompt)
    except Exception as e:
        print(f"case {i}: EXCEPTION {type(e).__name__}: {e}")
        all_ok = False
        continue
    if expected is None:
        if plan is None:
            print(f"case {i}: OK (null as expected)")
        elif expected is None and plan is None:
            print(f"case {i}: OK (null)")
        else:
            print(f"case {i}: FAIL got plan {plan!r} expected None")
            all_ok = False
        continue
    want_query, want_path = expected
    if plan is None:
        print(f"case {i}: FAIL plan is None, expected route query={want_query!r}")
        all_ok = False
        continue
    steps = plan['steps']
    if len(steps) != 2 or steps[0]['action'] != 'web_search' or steps[1]['action'] != 'write_file':
        print(f"case {i}: FAIL wrong steps {steps!r}")
        all_ok = False
        continue
    got_query = steps[0]['arguments'].get('query')
    got_path = steps[1]['arguments'].get('path')
    got_content = steps[1]['arguments'].get('content')
    q_ok = got_query == want_query
    p_ok = got_path == want_path
    c_ok = got_content == {'from_step': 1}
    status = "OK" if (q_ok and p_ok and c_ok) else "FAIL"
    if status == "FAIL":
        all_ok = False
    print(f"case {i}: {status} query={got_query!r} path={got_path!r} content={got_content!r}")
    if not q_ok:
        print(f"    expected query={want_query!r}")
    if not p_ok:
        print(f"    expected path={want_path!r}")

print("ALL OK" if all_ok else "SOME FAILED")
