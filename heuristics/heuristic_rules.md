# Heuristic Rules (A9)

1. Use only tool names from the active tool catalog.
2. Prefer one tool call when it is sufficient.
3. Parse structured tool outputs before answering.
4. If a tool fails, avoid immediate repeat of the same failed tool.
5. Reuse recent memory for follow-up requests when possible.
6. Return `FURTHER_PROCESSING_REQUIRED` for long/raw document output.
7. Preserve exact argument schema for each tool.
8. Do not invent fallback tools.
9. Keep execution focused on user scope.
10. Apply safety guardrails before tool execution.
