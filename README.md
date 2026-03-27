# Assignment 9 - Hybrid Planning for Decision Making

This implementation upgrades the starter agent into a hybrid-planning setup with heuristics, compact prompting, and historical indexing.

## What Was Implemented
- Framework bug fix in `core/context.py` (`format_history_for_llm` now uses session memory safely).
- Portable runtime config in `config/profiles.yaml` (`cwd: .`) for all MCP servers.
- OpenAI-compatible model stack in `modules/model_manager.py` and `config/models.json` (`openrouter`, `cerebras`, `longcat`).
- 10-rule heuristic layer in `heuristics/heuristic_rules.json` with runtime integration via `modules/heuristics.py`.
- Compact conservative planning prompt (<300 words) in `prompts/decision_prompt_conservative.txt`.
- Historical conversation indexing in `modules/history_store.py`, written to `memory/historical_conversation_store.json`.

## How To Run
1. Open `assignment9/`.
2. Ensure `.env` has at least one API key (`OPENROUTER_API_KEY` or `CEREBRAS_API_KEY` or `LONGCAT_API_KEY`).
3. Run:
   - `uv sync`
   - `uv run python agent.py`
4. Try sample queries, then type `exit` to stop.

## Validation Done
- Syntax checks passed with `python3 -m py_compile` on updated modules.
- Smoke test passed: query `Find 2 + 3 using available tools` returned final answer `5`.

## Why the same errors kept showing up (root causes)
1. **OpenRouter HTTP 402** — No credits on that key; every perception + plan call hit OpenRouter first until failover. **Fix:** default primary LLM is now **cerebras** in `config/profiles.yaml`; keep all three keys so `model_manager` can still rotate on failure.
2. **DuckDuckGo `KeyError: 'Heading' / 'results'`** — The tool returns `{"result": "<plain text>"}`, not Bing-style JSON. **Fix:** conservative prompt rule + tool docstring in `mcp_server_3.py`.
3. **`search_stored_documents` + Ollama refused** — Local embeddings on port 11434. **Fix:** use web tools for public sites, or run Ollama + `nomic-embed-text`.
4. **Perception “failed” with valid-looking JSON** — Extra prose after the JSON broke `json.loads` on the whole string. **Fix:** `extract_json_block` now parses the first JSON object even if explanation text follows.
5. **`FURTHER_PROCESSING_REQUIRED` burned outer steps** — The loop used `break` (exit inner `while`) so each hop consumed a **new step** and skipped memory logging. **Fix:** FURTHER now **continues** the inner loop (same step), logs memory, and decrements lifelines.

## Troubleshooting (common test failures)
- **OpenRouter `402` / “Insufficient credits”** — `ModelManager` automatically tries **openrouter → cerebras → longcat** when a call fails (credits, rate limits, many 5xx errors). Set all three keys in `.env` for seamless failover. Optional: `LLM_FALLBACK_ORDER=cerebras,longcat,openrouter` to change order. Primary is still `llm.text_generation` in `config/profiles.yaml` (tried first).
- **Multi-step web tasks stop at `[Max steps reached]`** — Planning now uses the same text as perception, including the continuation block after `FURTHER_PROCESSING_REQUIRED`, so the planner sees prior tool output. `max_steps` is raised to **5** in `config/profiles.yaml`.
- **`search_stored_documents` / Ollama `Connection refused`** — That tool uses embeddings at `http://localhost:11434`. Start Ollama with `nomic-embed-text`, or rely on `duckduckgo_search_results` + `convert_webpage_url_into_markdown` for public sites (see conservative prompt rules).
- **`Now give the same summary in 3 bullets`** — Only works in the **same** successful run where a summary was already produced. After `exit`, the next prompt is a **new** session with no prior answer unless you paste the summary yourself.
- **“Very niche topic” without a name** — Too vague for search; use a concrete topic string.
- **`'Heading'` / `'results'` KeyError from DuckDuckGo plans** — Search tools return `{"result": "<plain text block>"}`, not structured JSON. The planner prompt documents this; use `data["result"]` and summarize or follow up with `convert_webpage_url_into_markdown`.

## Files Added For A9 Deliverables
- `heuristics/heuristic_rules.md`
- `heuristics/heuristic_rules.json`
- `modules/heuristics.py`
- `modules/history_store.py`
