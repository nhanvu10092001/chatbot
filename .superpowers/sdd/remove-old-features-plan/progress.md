# SDD ledger — plan: /Users/si/.gemini/antigravity/brain/3c01aab3-85e8-4a0b-91d4-1a8a16c625f8/remove-old-features-plan.md

BASE commit: 99d58b6240587ebb16af524e49addaea042fde30
Branch: feat/remove-old-features

## Pre-flight conflict scan

| Task | T1 ↔ T3 | registry.py + config.py | Independent — registry removes field, config renames. Clean. |
| Task | T2 ↔ T3 | admin_router.py | Group 2 touches admin_router for clear_llm_cache; Group 3 also updates admin_router for settings rename. **Ruling: T3 runs AFTER T2 completes to avoid conflicts.** Cost if wrong: merge conflict, easy to fix. |
| Task | T4 ↔ T3 | langfuse_service.py | T4 removes settings.llm_model refs; T3 renames fields. T4 runs AFTER T3. Clean. |
| Task | T5 FE | types.ts ↔ SettingsModal.tsx ↔ App.tsx | All FE changes in one task — batched correctly. Clean. |

## Rulings
- Ruling: RAG_package excluded entirely per user instruction — cost if wrong: none (user explicitly stated).
- Ruling: topP/topK deleted (not implemented in backend) — cost if wrong: minor UX regression if someone wanted to add it later; easy to revert.
- Ruling: T3 dispatched AFTER T2 (admin_router touched by both) — cost if wrong: easy merge conflict.
- Ruling: T4 dispatched AFTER T3 (langfuse refs to renamed settings) — cost if wrong: import error caught by verification.

## Task Log
- Task 1: fix: remove ServiceBundle.llm=None latent bug, fix inspect_image (commit 1400e2f) — review in progress
- Task 1: complete (commit 1400e2f, review clean). Minor: brief files bundled in commit (non-breaking). Minor: defensive getattr(services, "llm") guards added in security.py + agent/__init__.py — noted for T3 follow-up cleanup.
- Task 2: fix round 1/5 — docker-compose healthchecks still target deleted /api/config (Important). Ruling: add GET /health to BE/main.py + update both docker-compose files. Cost if wrong: healthcheck still broken, easy to re-fix.
- Task 2: fix round 1/5 (1 addressed, 0 open — docker-compose healthcheck; commits a91e62e..b92f569)
- Task 2: complete (commits 1400e2f..b92f569, review clean after fix round 1)
