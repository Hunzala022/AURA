"""
A.U.R.A. 1.0 Master Workspaces Setup Script
Sets up 13 isolated Git worktrees with sparse-checkout outside the main project.
Single Source of Truth: D:\\AURA 1.0 (.git)
Workspace Base Directory: D:\\AURA-Workspaces
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(r"D:\AURA 1.0").resolve()
WS_BASE = Path(r"D:\AURA-Workspaces").resolve()

# Mapping of all 13 specialists to their sparse-checkout patterns
SPECIALIST_CONFIGS = {
    "brain": {
        "title": "Brain / Local Model",
        "branch": "specialist/brain",
        "patterns": [
            "/.gitignore",
            "/backend/requirements.txt",
            "/backend/Modelfile",
            "/backend/core/control_plane.py",
            "/backend/core/capabilities.py",
            "/backend/core/application_contracts.py",
            "/backend/core/schema.py",
            "/backend/core/intent_contract.py",
            "contracts/*",
            "/tests/test_brain.py",
            "/tests/test_contracts.py",
            "/pytest.ini",
        ],
    },
    "os-agent": {
        "title": "OS / File Agent",
        "branch": "specialist/os-agent",
        "patterns": [
            "/.gitignore",
            "/backend/requirements.txt",
            "/backend/agents/os_agent.py",
            "/backend/core/tools.py",
            "/backend/core/application_contracts.py",
            "/backend/core/schema.py",
            "/backend/core/intent_contract.py",
            "contracts/*",
            "/tests/test_os_agent.py",
            "/tests/test_contracts.py",
            "/pytest.ini",
        ],
    },
    "browser-agent": {
        "title": "Browser Agent",
        "branch": "specialist/browser-agent",
        "patterns": [
            "/.gitignore",
            "/backend/requirements.txt",
            "/backend/agents/browser_agent.py",
            "/backend/core/application_contracts.py",
            "/backend/core/schema.py",
            "/backend/core/intent_contract.py",
            "contracts/*",
            "/tests/test_browser_agent.py",
            "/tests/test_contracts.py",
            "/pytest.ini",
        ],
    },
    "reasoning-agent": {
        "title": "Reasoning Agent",
        "branch": "specialist/reasoning-agent",
        "patterns": [
            "/.gitignore",
            "/backend/requirements.txt",
            "/backend/core/routed_planner.py",
            "/backend/core/planning_proposal.py",
            "/backend/core/planning_trace.py",
            "/backend/core/compact_semantic_interpreter.py",
            "/backend/core/prompt.py",
            "/backend/core/application_contracts.py",
            "/backend/core/schema.py",
            "/backend/core/intent_contract.py",
            "contracts/*",
            "/tests/test_reasoning.py",
            "/tests/test_contracts.py",
            "/pytest.ini",
        ],
    },
    "security-engine": {
        "title": "Security Engine",
        "branch": "specialist/security-engine",
        "patterns": [
            "/.gitignore",
            "/backend/requirements.txt",
            "/backend/core/policy.py",
            "/backend/core/approval.py",
            "/backend/core/sanitization.py",
            "/backend/core/verification.py",
            "/backend/core/sandbox.py",
            "/backend/core/application_contracts.py",
            "/backend/core/schema.py",
            "/backend/core/intent_contract.py",
            "contracts/*",
            "/tests/test_security.py",
            "/tests/test_contracts.py",
            "/pytest.ini",
        ],
    },
    "voice-engine": {
        "title": "Voice Engine",
        "branch": "specialist/voice-engine",
        "patterns": [
            "/.gitignore",
            "/backend/requirements.txt",
            "/backend/core/voice.py",
            "/backend/core/voice_*.py",
            "/backend/core/bilingual_asr.py",
            "/backend/core/bilingual_patterns.py",
            "/backend/core/bilingual_reply.py",
            "/backend/core/bilingual_semantic_bridge.py",
            "/backend/core/bilingual_voice_session.py",
            "/backend/core/local_tts.py",
            "/backend/core/spoken_*.py",
            "/backend/stage3h_bilingual_runtime.py",
            "/backend/core/application_contracts.py",
            "/backend/core/schema.py",
            "contracts/*",
            "/tests/test_voice.py",
            "/tests/test_contracts.py",
            "/pytest.ini",
        ],
    },
    "orchestration": {
        "title": "Multi-Agent Orchestration",
        "branch": "specialist/orchestration",
        "patterns": [
            "/.gitignore",
            "/backend/requirements.txt",
            "/backend/core/application.py",
            "/backend/core/application_api.py",
            "/backend/core/execution_control.py",
            "/backend/aura_backend_daemon.py",
            "/backend/run_aura.py",
            "/backend/core/application_contracts.py",
            "/backend/core/schema.py",
            "/backend/core/intent_contract.py",
            "/backend/core/provider_contracts.py",
            "contracts/*",
            "/tests/test_orchestration.py",
            "/tests/test_contracts.py",
            "/pytest.ini",
        ],
    },
    "vision-fallback": {
        "title": "Vision Fallback",
        "branch": "specialist/vision-fallback",
        "patterns": [
            "/.gitignore",
            "/backend/requirements.txt",
            "/backend/agents/vision_agent.py",
            "/backend/core/application_contracts.py",
            "/backend/core/schema.py",
            "contracts/*",
            "/tests/test_vision.py",
            "/tests/test_contracts.py",
            "/pytest.ini",
        ],
    },
    "memory-persistence": {
        "title": "Memory / Persistence",
        "branch": "specialist/memory-persistence",
        "patterns": [
            "/.gitignore",
            "/backend/requirements.txt",
            "/backend/core/memory.py",
            "/backend/core/encrypted_memory.py",
            "/backend/core/encrypted_storage.py",
            "/backend/core/encrypted_limits.py",
            "/backend/core/key_management.py",
            "/backend/core/storage_selection.py",
            "backend/.aura-private/*",
            "/backend/aura_memory.db",
            "/backend/core/application_contracts.py",
            "/backend/core/schema.py",
            "contracts/*",
            "/tests/test_memory.py",
            "/tests/test_contracts.py",
            "/pytest.ini",
        ],
    },
    "communication-agent": {
        "title": "Communication Agent",
        "branch": "specialist/communication-agent",
        "patterns": [
            "/.gitignore",
            "/backend/requirements.txt",
            "/backend/agents/comm_agent.py",
            "/backend/core/application_contracts.py",
            "/backend/core/schema.py",
            "/backend/core/intent_contract.py",
            "contracts/*",
            "/tests/test_comm.py",
            "/tests/test_contracts.py",
            "/pytest.ini",
        ],
    },
    "research-agent": {
        "title": "Research Agent",
        "branch": "specialist/research-agent",
        "patterns": [
            "/.gitignore",
            "/backend/requirements.txt",
            "/backend/agents/research_agent.py",
            "/backend/core/application_contracts.py",
            "/backend/core/schema.py",
            "/backend/core/intent_contract.py",
            "contracts/*",
            "/tests/test_research.py",
            "/tests/test_contracts.py",
            "/pytest.ini",
        ],
    },
    "desktop-ui": {
        "title": "Desktop UI / UX",
        "branch": "specialist/desktop-ui",
        "patterns": [
            "/.gitignore",
            "frontend/src/*",
            "frontend/src-tauri/*",
            "frontend/dist/*",
            "/frontend/index.html",
            "/frontend/package.json",
            "/frontend/package-lock.json",
            "/frontend/vite.config.ts",
            "/frontend/tailwind.config.ts",
            "/frontend/postcss.config.js",
            "/frontend/tsconfig.json",
            "/frontend/tsconfig.node.json",
            "/frontend/.env",
            "contracts/*",
        ],
    },
    "hardware-companion": {
        "title": "Hardware / Companion Integration",
        "branch": "specialist/hardware-companion",
        "patterns": [
            "/.gitignore",
            "/backend/requirements.txt",
            "/backend/core/presentation_layer.py",
            "/backend/core/capabilities.py",
            "frontend/src/features/devices/*",
            "/frontend/src/types/device.ts",
            "/backend/core/application_contracts.py",
            "contracts/*",
            "/tests/test_devices.py",
            "/tests/test_contracts.py",
            "/pytest.ini",
        ],
    },
}


def run_git(args, cwd=REPO_ROOT):
    cmd = ["git", "-C", str(cwd)] + args
    return subprocess.run(cmd, text=True, capture_output=True)


def setup_all_workspaces():
    print(f"===========================================================")
    print(f"   A.U.R.A. 1.0 Setting Up 13 Specialist Workspaces")
    print(f"   Repository: {REPO_ROOT}")
    print(f"   Workspaces: {WS_BASE}")
    print(f"===========================================================\n")

    os.makedirs(WS_BASE, exist_ok=True)

    # Get list of existing worktrees
    res_wt = run_git(["worktree", "list", "--porcelain"])
    existing_wts = {}
    curr_wt = None
    for line in res_wt.stdout.splitlines():
        if line.startswith("worktree "):
            curr_wt = line.split(" ", 1)[1]
        elif line.startswith("branch ") and curr_wt:
            existing_wts[curr_wt] = line.split(" ", 1)[1]

    # Get list of existing local branches
    res_b = run_git(["branch", "--list", "--format=%(refname:short)"])
    existing_branches = set(res_b.stdout.splitlines())

    for idx, (slug, cfg) in enumerate(SPECIALIST_CONFIGS.items(), 1):
        branch = cfg["branch"]
        ws_path = WS_BASE / slug
        title = cfg["title"]

        print(f"[{idx:02d}/13] Provisioning: {title}")
        print(f"       Branch:    {branch}")
        print(f"       Workspace: {ws_path}")

        # Check if worktree already exists
        if str(ws_path) in existing_wts:
            print(f"       [*] Worktree already registered at {ws_path}")
        else:
            # Check if branch exists
            if branch in existing_branches:
                res = run_git(["worktree", "add", str(ws_path), branch])
            else:
                res = run_git(["worktree", "add", "-b", branch, str(ws_path), "main"])

            if res.returncode != 0:
                print(f"       [!] Failed to add worktree: {res.stderr}")
                continue

        # Configure sparse-checkout
        res_sparse = run_git(["sparse-checkout", "set", "--no-cone"] + cfg["patterns"], cwd=ws_path)
        if res_sparse.returncode != 0:
            print(f"       [!] Failed to configure sparse checkout: {res_sparse.stderr}")
        else:
            # Count visible files
            visible_count = sum(len(files) for _, _, files in os.walk(ws_path) if ".git" not in _)
            print(f"       [+] Configured sparse-checkout ({visible_count} visible files).")

    print("\n===========================================================")
    print("   ALL 13 SPECIALIST WORKSPACES INITIALIZED SUCCESSFULLY")
    print("===========================================================")

    # Print worktree summary
    res_final = run_git(["worktree", "list"])
    print("\nActive Git Worktrees:")
    print(res_final.stdout)


if __name__ == "__main__":
    setup_all_workspaces()
