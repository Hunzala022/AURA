# A.U.R.A. 1.0 Shared Interface & Boundary Contracts

This directory contains the immutable shared contracts that bind the 13 specialist workspaces into a single, unified AURA application.

## Principles of Modular Isolation

1. **Monorepo Single Source of Truth:**
   All 13 specialist workspaces are connected to the central repository at `D:\AURA 1.0`. There are **no separate repositories**.
2. **Sparse Checkout Worktrees:**
   Each specialist workspace outside `D:\AURA 1.0` checks out **only** its assigned modules, relevant tests, and this `contracts/` directory.
3. **Contract Immutability:**
   Specialists may **implement** or **call** interfaces defined in `interfaces.py` and `models.py`. Specialists must **never unilaterally alter** public method signatures, DTO field names, or event schemas without an architectural RFC and central integration gate approval.
4. **Boundary Policy:**
   `boundaries.py` defines the exact files owned by each specialist. The integration gate rejects any PR or merge that modifies files outside a specialist's assigned domain.

## Specialist Workspaces Directory

| Specialist Area | Git Branch | Workspace Path | Primary Files |
| :--- | :--- | :--- | :--- |
| **Brain / Local Model** | `specialist/brain` | `D:\AURA-Workspaces\brain` | `backend/Modelfile`, `backend/core/control_plane.py` |
| **OS / File Agent** | `specialist/os-agent` | `D:\AURA-Workspaces\os-agent` | `backend/agents/os_agent.py`, `backend/core/tools.py` |
| **Browser Agent** | `specialist/browser-agent` | `D:\AURA-Workspaces\browser-agent` | `backend/agents/browser_agent.py` |
| **Reasoning Agent** | `specialist/reasoning-agent` | `D:\AURA-Workspaces\reasoning-agent` | `backend/core/routed_planner.py`, `planning_proposal.py` |
| **Security Engine** | `specialist/security-engine` | `D:\AURA-Workspaces\security-engine` | `backend/core/policy.py`, `approval.py`, `sandbox.py` |
| **Voice Engine** | `specialist/voice-engine` | `D:\AURA-Workspaces\voice-engine` | `backend/core/voice.py`, `bilingual_asr.py`, `local_tts.py` |
| **Orchestration** | `specialist/orchestration` | `D:\AURA-Workspaces\orchestration` | `backend/core/application.py`, `aura_backend_daemon.py` |
| **Vision Fallback** | `specialist/vision-fallback` | `D:\AURA-Workspaces\vision-fallback` | `backend/agents/vision_agent.py` |
| **Memory / Persistence** | `specialist/memory-persistence` | `D:\AURA-Workspaces\memory-persistence` | `backend/core/encrypted_storage.py`, `memory.py` |
| **Communication Agent**| `specialist/communication-agent`| `D:\AURA-Workspaces\communication-agent`| `backend/agents/comm_agent.py` |
| **Research Agent** | `specialist/research-agent` | `D:\AURA-Workspaces\research-agent` | `backend/agents/research_agent.py` |
| **Desktop UI / UX** | `specialist/desktop-ui` | `D:\AURA-Workspaces\desktop-ui` | `frontend/src/`, `vite.config.ts`, `package.json` |
| **Hardware Companion** | `specialist/hardware-companion`| `D:\AURA-Workspaces\hardware-companion`| `backend/core/presentation_layer.py`, `devices/` |
