"""
A.U.R.A. 1.0 Specialist Domain Boundaries & Path Policies
Formal definition of authorized paths for each of the 13 specialist workspaces.
Used by Git integration scripts, CI gates, and pre-commit hooks to verify isolation.
"""
from typing import Any, Dict, List, Set
from pathlib import Path

# Shared paths accessible by ALL specialists (read/import)
UNIVERSAL_SHARED_PATHS: List[str] = [
    "contracts/*",
    "backend/core/application_contracts.py",
    "backend/core/schema.py",
    "backend/core/intent_contract.py",
    "backend/core/provider_contracts.py",
    "backend/requirements.txt",
    ".gitignore",
]

# Specialist module ownership mapping
SPECIALIST_DOMAINS: Dict[str, Dict[str, Any]] = {
    "brain": {
        "title": "Brain / Local Model",
        "branch": "specialist/brain",
        "workspace_dir": "brain",
        "assigned_paths": [
            "backend/Modelfile",
            "backend/core/control_plane.py",
            "backend/core/capabilities.py",
            "tests/test_brain.py",
        ],
        "shared_dependencies": UNIVERSAL_SHARED_PATHS,
    },
    "os-agent": {
        "title": "OS / File Agent",
        "branch": "specialist/os-agent",
        "workspace_dir": "os-agent",
        "assigned_paths": [
            "backend/agents/os_agent.py",
            "backend/core/tools.py",
            "tests/test_os_agent.py",
        ],
        "shared_dependencies": UNIVERSAL_SHARED_PATHS,
    },
    "browser-agent": {
        "title": "Browser Agent",
        "branch": "specialist/browser-agent",
        "workspace_dir": "browser-agent",
        "assigned_paths": [
            "backend/agents/browser_agent.py",
            "tests/test_browser_agent.py",
        ],
        "shared_dependencies": UNIVERSAL_SHARED_PATHS,
    },
    "reasoning-agent": {
        "title": "Reasoning Agent",
        "branch": "specialist/reasoning-agent",
        "workspace_dir": "reasoning-agent",
        "assigned_paths": [
            "backend/core/routed_planner.py",
            "backend/core/planning_proposal.py",
            "backend/core/planning_trace.py",
            "backend/core/compact_semantic_interpreter.py",
            "backend/core/prompt.py",
            "tests/test_reasoning.py",
        ],
        "shared_dependencies": UNIVERSAL_SHARED_PATHS,
    },
    "security-engine": {
        "title": "Security Engine",
        "branch": "specialist/security-engine",
        "workspace_dir": "security-engine",
        "assigned_paths": [
            "backend/core/policy.py",
            "backend/core/approval.py",
            "backend/core/sanitization.py",
            "backend/core/verification.py",
            "backend/core/sandbox.py",
            "tests/test_security.py",
        ],
        "shared_dependencies": UNIVERSAL_SHARED_PATHS,
    },
    "voice-engine": {
        "title": "Voice Engine",
        "branch": "specialist/voice-engine",
        "workspace_dir": "voice-engine",
        "assigned_paths": [
            "backend/core/voice.py",
            "backend/core/voice_*.py",
            "backend/core/bilingual_asr.py",
            "backend/core/bilingual_patterns.py",
            "backend/core/bilingual_reply.py",
            "backend/core/bilingual_semantic_bridge.py",
            "backend/core/bilingual_voice_session.py",
            "backend/core/local_tts.py",
            "backend/core/spoken_*.py",
            "backend/stage3h_bilingual_runtime.py",
            "backend/piper_tts_cli.py",
            "backend/aura_backend_daemon.py",
            "voice_assets.lock.json",
            "models/voice/*",
            "tests/test_voice.py",
        ],
        "shared_dependencies": UNIVERSAL_SHARED_PATHS,
    },
    "orchestration": {
        "title": "Multi-Agent Orchestration",
        "branch": "specialist/orchestration",
        "workspace_dir": "orchestration",
        "assigned_paths": [
            "backend/core/application.py",
            "backend/core/application_api.py",
            "backend/core/execution_control.py",
            "backend/aura_backend_daemon.py",
            "backend/run_aura.py",
            "tests/test_orchestration.py",
        ],
        "shared_dependencies": UNIVERSAL_SHARED_PATHS,
    },
    "vision-fallback": {
        "title": "Vision Fallback",
        "branch": "specialist/vision-fallback",
        "workspace_dir": "vision-fallback",
        "assigned_paths": [
            "backend/agents/vision_agent.py",
            "tests/test_vision.py",
        ],
        "shared_dependencies": UNIVERSAL_SHARED_PATHS,
    },
    "memory-persistence": {
        "title": "Memory / Persistence",
        "branch": "specialist/memory-persistence",
        "workspace_dir": "memory-persistence",
        "assigned_paths": [
            "backend/core/memory.py",
            "backend/core/encrypted_memory.py",
            "backend/core/encrypted_storage.py",
            "backend/core/encrypted_limits.py",
            "backend/core/key_management.py",
            "backend/core/storage_selection.py",
            "backend/.aura-private/*",
            "backend/aura_memory.db",
            "tests/test_memory.py",
        ],
        "shared_dependencies": UNIVERSAL_SHARED_PATHS,
    },
    "communication-agent": {
        "title": "Communication Agent",
        "branch": "specialist/communication-agent",
        "workspace_dir": "communication-agent",
        "assigned_paths": [
            "backend/agents/comm_agent.py",
            "tests/test_comm.py",
        ],
        "shared_dependencies": UNIVERSAL_SHARED_PATHS,
    },
    "research-agent": {
        "title": "Research Agent",
        "branch": "specialist/research-agent",
        "workspace_dir": "research-agent",
        "assigned_paths": [
            "backend/agents/research_agent.py",
            "tests/test_research.py",
        ],
        "shared_dependencies": UNIVERSAL_SHARED_PATHS,
    },
    "desktop-ui": {
        "title": "Desktop UI / UX",
        "branch": "specialist/desktop-ui",
        "workspace_dir": "desktop-ui",
        "assigned_paths": [
            "frontend/src/*",
            "frontend/src-tauri/*",
            "frontend/dist/*",
            "frontend/index.html",
            "frontend/package.json",
            "frontend/package-lock.json",
            "frontend/vite.config.*",
            "frontend/tailwind.config.ts",
            "frontend/postcss.config.js",
            "frontend/tsconfig.json",
            "frontend/tsconfig.node.json",
            "frontend/.env",
        ],
        "shared_dependencies": UNIVERSAL_SHARED_PATHS + ["frontend/src/types/*"],
    },
    "hardware-companion": {
        "title": "Hardware / Companion Integration",
        "branch": "specialist/hardware-companion",
        "workspace_dir": "hardware-companion",
        "assigned_paths": [
            "backend/core/presentation_layer.py",
            "backend/core/capabilities.py",
            "frontend/src/features/devices/*",
            "frontend/src/types/device.ts",
            "tests/test_devices.py",
        ],
        "shared_dependencies": UNIVERSAL_SHARED_PATHS,
    },
}


def get_specialist_boundaries(slug: str) -> List[str]:
    """Returns combined assigned and shared paths for sparse-checkout."""
    spec = SPECIALIST_DOMAINS.get(slug)
    if not spec:
        raise ValueError(f"Unknown specialist slug: {slug}")
    return spec["assigned_paths"] + spec["shared_dependencies"]


def is_path_authorized_for_specialist(specialist_slug: str, file_path: str) -> bool:
    """Verifies whether a file change belongs to the specialist's boundary."""
    import fnmatch
    spec = SPECIALIST_DOMAINS.get(specialist_slug)
    if not spec:
        return False
    norm_path = file_path.replace("\\", "/")
    authorized_patterns = spec.get("assigned_paths", []) + spec.get("shared_dependencies", [])
    for pattern in authorized_patterns:
        pat = pattern.replace("\\", "/")
        if fnmatch.fnmatch(norm_path, pat):
            return True
        if pat.endswith("/*"):
            if norm_path.startswith(pat[:-2]):
                return True
        elif pat.endswith("*"):
            if norm_path.startswith(pat[:-1]):
                return True
        elif norm_path == pat:
            return True
    return False
