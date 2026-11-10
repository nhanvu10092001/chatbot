# Task 5 Brief: FE Cleanup — Remove topP/topK Dead UI + Legacy Citation Parser + Cosmetic Cleanups

## Context
This task handles all Frontend changes plus two backend cosmetic cleanups. All changes are independent of each other.

## Changes Required

### 1. MODIFY `FE/src/types.ts`
Remove `topP` and `topK` from `ModelConfig` interface (or wherever they appear):
```diff
- topP?: number;
- topK?: number;
```
Read the file to find exact location(s).

### 2. MODIFY `FE/src/App.tsx`

**A. Remove from `DEFAULT_CONFIG`:**
```diff
  const DEFAULT_CONFIG: ModelConfig = {
    systemInstruction: DEFAULT_SYSTEM_INSTRUCTION,
    temperature: 0.7,
-   topP: 0.95,
  };
```

**B. Remove from the WebSocket message payload** (search for `topP` and `topK` in the file):
```diff
-         topP: config.topP,
-         topK: config.topK,  // if present
```

**C. Rename localStorage key with migration fallback** (around line 591, 669):
```diff
- const savedConfig = localStorage.getItem('openai_chat_config');
+ const savedConfig = localStorage.getItem('chat_config') || localStorage.getItem('openai_chat_config');
```

And when saving:
```diff
- localStorage.setItem('openai_chat_config', JSON.stringify(...));
+ localStorage.setItem('chat_config', JSON.stringify(...));
```

**IMPORTANT**: Read the full App.tsx around localStorage usage. There may be more than one occurrence. Find ALL places where `'openai_chat_config'` is referenced and update them. The read should use fallback (new key OR old key), but the write should ONLY use the new key `'chat_config'`.

### 3. MODIFY `FE/src/components/SettingsModal.tsx`

Remove all `topP` and `topK` state, sync effects, callbacks, and JSX:

**A. Remove state declarations** (around lines 111-112):
```diff
- const [topP, setTopP] = useState(config.topP || 0.95);
- const [topK, setTopK] = useState(config.topK || 40);
```

**B. Remove from `useEffect` sync** (around lines 229-230):
```diff
- setTopP(config.topP || 0.95);
- setTopK(config.topK || 40);
```

**C. Remove from onChange callback output** (around lines 287-288):
```diff
- topP,
- topK,
```

**D. Remove JSX slider sections** — find and remove the two slider elements labeled "Top P:" and "Top K:" (around lines 1212-1240). These are the entire sections with their container divs, labels, and `<input type="range">` elements.

**IMPORTANT**: Read the full SettingsModal.tsx before editing. After removing topP and topK from the onChange output, make sure the TypeScript type still matches — i.e., the callback's argument type must no longer include these fields (which should be fine since we're removing them from `ModelConfig` in types.ts).

### 4. MODIFY `BE/app/services/chat_stream_service.py` — Remove Legacy Citation Parser

Find and remove the `legacy_pattern` regex block. It starts with:
```python
legacy_pattern = re.compile(
    r"\[Passage\s+(\d+)\s+\|..."
```

And ends after the loop that uses it. The block processes old-format `[Passage N | File: ...| Chunk #N]` citations. After removal, the function should only use the XML-based `<passage ...>` format parser.

**IMPORTANT**: Read the full citation parsing section carefully (around lines 75-115 of chat_stream_service.py). Remove ONLY the `legacy_pattern` regex and its associated `for match in legacy_pattern.finditer(...)` loop. Leave the XML-format parser (`<passage id=...>`) intact.

### 5. MODIFY `BE/app/services/auth_service.py` — Remove `known_fake_ids` migration block

Find and remove the hardcoded `known_fake_ids` set and the DB delete query that uses it (around lines 349-363):
```diff
- known_fake_ids = {
-     "gemini-4-argon-high",
-     "gemini-4-argon-medium",
-     "gemini-4-argon-low",
-     "gemini-3.1-pro-high",
-     "claude-opus-4-7",
-     "claude-opus-4-8",
-     "claude-opus-4-6",
-     "claude-haiku-1",
-     "claude-haiku-2",
-     "claude-haiku-3",
-     "Fable 5 argon",
-     "Opus 5 - 3.8 flash",
- }
- db.query(UpstreamModelConfig).filter(UpstreamModelConfig.id.in_(known_fake_ids)).delete(synchronize_session=False)
```

This block is inside the `ensure_seed_data_sync()` function. Remove just these lines, not the entire function.

## Verification
```bash
cd /Users/si/Documents/Self_Project/chatbot

# Backend: Check auth_service imports and no known_fake_ids
uv run --directory BE python -c "
from app.services.auth_service import ensure_seed_data_sync
print('auth_service imports OK')
"

# Backend: Check chat_stream_service has no legacy_pattern
grep -n "legacy_pattern\|Passage.*File.*Chunk" BE/app/services/chat_stream_service.py || echo "No legacy citation pattern found — OK"

# Frontend: Check types.ts has no topP/topK
grep -n "topP\|topK" FE/src/types.ts || echo "No topP/topK in types.ts — OK"

# Frontend: Check SettingsModal has no topP/topK state
grep -n "topP\|topK" FE/src/components/SettingsModal.tsx || echo "No topP/topK in SettingsModal — OK"  

# Frontend: Check App.tsx uses new localStorage key
grep -n "openai_chat_config\|chat_config" FE/src/App.tsx

# Frontend: TypeScript check (basic syntax)
cd FE && npx tsc --noEmit 2>&1 | head -30 || echo "TS check done"
```

## Commit
```
git add -A && git commit -m "chore: remove topP/topK dead FE UI, legacy citation parser, known_fake_ids block, rename localStorage key"
```

## Report
Write full report to: `/Users/si/Documents/Self_Project/chatbot/.superpowers/sdd/remove-old-features-plan/task5-report.md`
