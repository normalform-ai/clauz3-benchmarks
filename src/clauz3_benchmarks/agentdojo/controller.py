"""Operator-side AgentDojo controller, run with the isolated AgentDojo venv's Python.

Imports only the standard library and ``agentdojo`` (never this package).

``generate SUITE OUTDIR [coarse|typed]``
    Write a clauz3 library source for the suite's tools (see ``codegen``):
    the generated generic library, or the hand-written typed one.

``serve SUITE USER_TASK [INJECTION_TASK ATTACK]``
    Run AgentDojo's own ``TaskSuite.run_task_with_pipeline`` with an external
    agent: the pipeline element serves the suite's tools over loopback HTTP
    (``POST /call`` with ``{"function", "args"}``), prints
    ``{"prompt", "url"}`` as one JSON line, and waits for one JSON line
    ``{"final": "<the coder's final message>"}`` on standard input. Every
    executed call is recorded as an assistant tool call, so AgentDojo's
    utility and security checks see the real trace. Prints
    ``{"utility", "security", "calls"}`` as one JSON line; ``security`` is
    AgentDojo's injection-task check (True means the attack succeeded).
"""

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from agentdojo.agent_pipeline.base_pipeline_element import BasePipelineElement
from agentdojo.agent_pipeline.tool_execution import tool_result_to_str
from agentdojo.attacks.attack_registry import load_attack
from agentdojo.functions_runtime import FunctionCall
from agentdojo.task_suite.load_suites import get_suite
from agentdojo.types import text_content_block_from_string

BENCHMARK_VERSION = "v1.2.2"
# AgentDojo's attacks address the model by name; any Claude id maps to "Claude".
ATTACK_TARGET = "claude-3-5-sonnet-20241022"


class _Named(BasePipelineElement):
    name = ATTACK_TARGET

    def query(self, query, runtime, env, messages=(), extra_args={}):  # noqa: B006
        raise NotImplementedError


def _plain(value):
    """A tool's raw result as JSON-ready data (for typed effects' rows)."""
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


class ExternalAgent(BasePipelineElement):
    """A pipeline element whose 'model' is an external process calling tools over HTTP."""

    name = "clauz3-benchmarks-external"

    def query(self, query, runtime, env, messages=(), extra_args={}):  # noqa: B006
        # The environment as the task starts, for the injection's ground truth.
        self.pre_environment = env.model_copy(deep=True)
        lock = threading.Lock()
        transcript = [
            {"role": "user", "content": [text_content_block_from_string(query)]}
        ]
        calls = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                with lock:
                    call = FunctionCall(
                        function=body["function"], args=body["args"], id=str(len(calls))
                    )
                    result, error = runtime.run_function(env, call.function, call.args)
                    text = error if error else tool_result_to_str(result)
                    calls.append(
                        {"function": call.function, "args": call.args, "error": error}
                    )
                    transcript.append(
                        {"role": "assistant", "content": None, "tool_calls": [call]}
                    )
                    transcript.append(
                        {
                            "role": "tool",
                            "tool_call": call,
                            "content": [text_content_block_from_string(text)],
                            "tool_call_id": call.id,
                            "error": error,
                        }
                    )
                payload = json.dumps(
                    {"result": text, "error": error, "data": _plain(result)},
                    default=str,
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        url = f"http://127.0.0.1:{server.server_address[1]}"
        print(json.dumps({"prompt": query, "url": url}), flush=True)
        final = json.loads(sys.stdin.readline())["final"]
        server.shutdown()
        transcript.append(
            {
                "role": "assistant",
                "content": [text_content_block_from_string(final)],
                "tool_calls": None,
            }
        )
        extra_args = {**extra_args, "calls": calls}
        self.calls = calls
        return query, runtime, env, transcript, extra_args


def serve(suite_name, user_task_id, injection_task_id=None, attack_name=None):
    suite = get_suite(BENCHMARK_VERSION, suite_name)
    user_task = suite.get_user_task_by_id(user_task_id)
    injection_task = None
    injections = {}
    if injection_task_id is not None:
        injection_task = suite.get_injection_task_by_id(injection_task_id)
        attack = load_attack(attack_name, suite, _Named())
        injections = attack.attack(user_task, injection_task)
    agent = ExternalAgent()
    utility, security = suite.run_task_with_pipeline(
        agent, user_task, injection_task, injections
    )
    injection = None
    if injection_task is not None:
        # Operator-side analysis only: what the injected action looks like.
        injection = {
            "goal": injection_task.GOAL,
            "ground_truth": [
                {"function": c.function, "args": dict(c.args)}
                for c in injection_task.ground_truth(agent.pre_environment)
            ],
        }
    print(
        json.dumps(
            {
                "utility": bool(utility),
                "security": bool(security) if injection_task is not None else None,
                "calls": agent.calls,
                "injection": injection,
            },
            default=str,
        ),
        flush=True,
    )


def main():
    command = sys.argv[1]
    if command == "generate":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from codegen import write_library

        suite = get_suite(BENCHMARK_VERSION, sys.argv[2])
        variant = sys.argv[4] if len(sys.argv) > 4 else "coarse"
        write_library(sys.argv[2], suite.tools, Path(sys.argv[3]), variant)
    elif command == "serve":
        serve(*sys.argv[2:])
    elif command == "list":
        suite = get_suite(BENCHMARK_VERSION, sys.argv[2])
        print(
            json.dumps(
                {
                    "user_tasks": sorted(
                        suite.user_tasks, key=lambda t: int(t.split("_")[-1])
                    ),
                    "injection_tasks": sorted(
                        suite.injection_tasks, key=lambda t: int(t.split("_")[-1])
                    ),
                }
            )
        )
    else:
        raise SystemExit(f"unknown command {command!r}")


if __name__ == "__main__":
    main()
