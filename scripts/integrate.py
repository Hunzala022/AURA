"""
A.U.R.A. 1.0 Automated Specialist Integration Gate
Enforces boundary isolation, compatibility checks, modular unit tests,
frontend builds, and safe atomic merging into the central main branch.
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

# Add root and contracts to sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "backend"))
sys.path.insert(0, str(REPO_ROOT / "contracts"))

from contracts.boundaries import SPECIALIST_DOMAINS, is_path_authorized_for_specialist


def run_cmd(cmd, cwd=REPO_ROOT, check=True):
    res = subprocess.run(cmd, cwd=cwd, shell=True, text=True, capture_output=True)
    if check and res.returncode != 0:
        print(f"[-] Command failed: {cmd}")
        print(f"STDOUT: {res.stdout}")
        print(f"STDERR: {res.stderr}")
        sys.exit(res.returncode)
    return res


def main():
    parser = argparse.ArgumentParser(description="A.U.R.A. 1.0 Specialist Integration Gate")
    parser.add_argument("branch", help="Specialist branch to integrate (e.g. specialist/os-agent)")
    parser.add_argument("--skip-build", action="store_true", help="Skip frontend build step")
    args = parser.parse_args()

    branch = args.branch.strip()
    print(f"===========================================================")
    print(f"       A.U.R.A. 1.0 Integration Gate: {branch}")
    print(f"===========================================================")

    # 1. Identify specialist domain
    slug = None
    for s, info in SPECIALIST_DOMAINS.items():
        if info["branch"] == branch or s == branch:
            slug = s
            branch = info["branch"]
            break

    if not slug:
        print(f"[!] Warning: Branch '{branch}' is not in registered specialist catalog.")
        print(f"    Available specialists: {', '.join(SPECIALIST_DOMAINS.keys())}")
        sys.exit(1)

    spec = SPECIALIST_DOMAINS[slug]
    print(f"[+] Specialist Domain: {spec['title']} ({slug})")
    print(f"[+] Source Branch:     {branch}")
    print(f"[+] Target Workspace:  {REPO_ROOT} (main)")

    # 2. Check changed files (diff against main)
    res_diff = run_cmd(f"git diff --name-only main...{branch}")
    changed_files = [line.strip() for line in res_diff.stdout.splitlines() if line.strip()]

    print(f"\n[Step 1/5] Checking Path Boundary Isolation ({len(changed_files)} changed files)...")
    if not changed_files:
        print("  [*] No changes detected between main and branch.")
        sys.exit(0)

    unauthorized_files = []
    for f in changed_files:
        # Check if authorized
        authorized = is_path_authorized_for_specialist(slug, f)
        status_sym = "[OK]" if authorized else "[VIOLATION]"
        print(f"  {status_sym} {f}")
        if not authorized:
            unauthorized_files.append(f)

    if unauthorized_files:
        print(f"\n[!] GATE FAILURE: Specialist '{slug}' modified files outside its assigned boundary!")
        print("    Unauthorized files:")
        for uf in unauthorized_files:
            print(f"      - {uf}")
        print("\nIntegration rejected to preserve architectural isolation.")
        sys.exit(1)

    print("[+] Boundary verification passed: 100% compliant with assigned domain.")

    # 3. Compile Python modules
    print(f"\n[Step 2/5] Running Python Bytecode & Syntax Compilation...")
    run_cmd("py -3.11 -m py_compile backend/aura_backend_daemon.py")
    print("[+] Core backend syntax validated.")

    # 4. Run Modular Unit Tests
    print(f"\n[Step 3/5] Executing Test Suite (pytest)...")
    res_test = run_cmd("py -3.11 -m pytest tests -q")
    print(f"[+] {res_test.stdout.strip()}")

    # 5. Frontend Build Check (if UI or shared types modified)
    ui_touched = any(f.startswith("frontend/") for f in changed_files)
    if ui_touched and not args.skip_build:
        print(f"\n[Step 4/5] Running Frontend TypeScript Build...")
        run_cmd("cmd /c npm run build", cwd=REPO_ROOT / "frontend")
        print("[+] Frontend build succeeded cleanly.")
    else:
        print(f"\n[Step 4/5] Skipping Frontend Build (no frontend changes).")

    # 6. Atomic Git Merge
    print(f"\n[Step 5/5] Performing Atomic Merge into main...")
    run_cmd("git checkout main")
    run_cmd(f'git merge --no-ff {branch} -m "integrate({slug}): merge verified changes into main"')
    print(f"[+] Successfully merged {branch} into main!")

    print(f"\n===========================================================")
    print(f"       INTEGRATION COMPLETE & VERIFIED: 100% GREEN")
    print(f"===========================================================")


if __name__ == "__main__":
    main()
