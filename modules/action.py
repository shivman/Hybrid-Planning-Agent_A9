# modules/action.py

from typing import Dict, Any, Union
from pydantic import BaseModel
import asyncio
import types
import json


# Optional logging fallback
try:
    from agent import log
except ImportError:
    import datetime
    def log(stage: str, msg: str):
        now = datetime.datetime.now().strftime("%H:%M:%S")
        print(f"[{now}] [{stage}] {msg}")

class ToolCallResult(BaseModel):
    tool_name: str
    arguments: Dict[str, Any]
    result: Union[str, list, dict]
    raw_response: Any

MAX_TOOL_CALLS_PER_PLAN = 5

async def run_python_sandbox(code: str, dispatcher: Any) -> str:
    print("[action] 🔍 Entered run_python_sandbox()")

    # Create a fresh module scope
    sandbox = types.ModuleType("sandbox")

    try:
        # Patch MCP client with real dispatcher
        class SandboxMCP:
            def __init__(self, dispatcher):
                self.dispatcher = dispatcher
                self.call_count = 0

            @staticmethod
            def _extract_text(result: Any) -> str:
                try:
                    if hasattr(result, "content") and result.content:
                        first = result.content[0]
                        return getattr(first, "text", "") or ""
                except Exception:
                    pass
                return str(result)

            @staticmethod
            def _is_missing_input_error(result: Any) -> bool:
                text = SandboxMCP._extract_text(result)
                text_l = text.lower()
                return "validation error" in text_l and "field required" in text_l and "\ninput\n" in text_l

            def _normalize_args_from_schema(self, tool_name: str, args: dict) -> dict:
                if not isinstance(args, dict):
                    return args
                entry = getattr(self.dispatcher, "tool_map", {}).get(tool_name, {})
                tool = entry.get("tool")
                schema = getattr(tool, "inputSchema", None) if tool else None
                if not isinstance(schema, dict):
                    return args

                normalized = dict(args)
                props = schema.get("properties", {}) or {}
                if "input" in props and "input" not in normalized:
                    normalized = {"input": normalized}

                payload = normalized.get("input")
                if not isinstance(payload, dict):
                    return normalized

                # If planner passed {"input": {"result": ...}} and model expects one field, map it.
                input_schema = None
                input_prop = props.get("input", {})
                if isinstance(input_prop, dict):
                    ref = input_prop.get("$ref")
                    if isinstance(ref, str) and ref.startswith("#/$defs/"):
                        def_name = ref.split("/")[-1]
                        input_schema = (schema.get("$defs", {}) or {}).get(def_name)
                if not isinstance(input_schema, dict):
                    return normalized

                field_props = input_schema.get("properties", {}) or {}
                required = input_schema.get("required", []) or []
                if set(payload.keys()) == {"result"} and len(required) == 1:
                    payload = {required[0]: payload.get("result")}
                else:
                    # If specific fields received {"result": value}, unwrap for each field.
                    payload = dict(payload)
                    for k in list(payload.keys()):
                        v = payload[k]
                        if isinstance(v, dict) and "result" in v:
                            payload[k] = v["result"]

                normalized["input"] = payload
                return normalized

            async def call_tool(self, tool_name: str, input_dict: dict):
                self.call_count += 1
                if self.call_count > MAX_TOOL_CALLS_PER_PLAN:
                    raise RuntimeError(f"Exceeded max tool calls ({MAX_TOOL_CALLS_PER_PLAN}) in solve() plan.")

                input_dict = self._normalize_args_from_schema(tool_name, input_dict)

                # First attempt: raw payload from planner
                result = await self.dispatcher.call_tool(tool_name, input_dict)

                # Automatic recovery for common planner mismatch:
                # tool expects {"input": {...}} but planner sent flat args.
                if self._is_missing_input_error(result) and isinstance(input_dict, dict) and "input" not in input_dict:
                    wrapped = {"input": input_dict}
                    result = await self.dispatcher.call_tool(tool_name, wrapped)

                return result

        sandbox.mcp = SandboxMCP(dispatcher)

        # Preload safe built-ins into the sandbox
        import json, re
        sandbox.__dict__["json"] = json
        sandbox.__dict__["re"] = re

        # Execute solve fn dynamically
        exec(compile(code, "<solve_plan>", "exec"), sandbox.__dict__)

        solve_fn = sandbox.__dict__.get("solve")
        if solve_fn is None:
            raise ValueError("No solve() function found in plan.")

        if asyncio.iscoroutinefunction(solve_fn):
            result = await solve_fn()
        else:
            result = solve_fn()

        # Clean result formatting
        if isinstance(result, dict) and "result" in result:
            return f"{result['result']}"
        elif isinstance(result, dict):
            return f"{json.dumps(result)}"
        elif isinstance(result, list):
            return f"{' '.join(str(r) for r in result)}"
        else:
            return f"{result}"






    except Exception as e:
        log("sandbox", f"⚠️ Execution error: {e}")
        return f"[sandbox error: {str(e)}]"
