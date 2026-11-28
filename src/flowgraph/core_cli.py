"""Headless command-line entry point for the binary FlowGraph core wheel."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from flowgraph.application.workflow_cli import (
    WorkflowCliError,
    execute_cli_workflow,
    format_workflow_outputs,
    inspect_workflow,
    parse_inputs,
    parse_overrides,
    workflow_outputs,
    write_json_output,
)
from flowgraph.application.workflow_core import WorkflowError

DEFAULT_EDITOR_ORIGIN = "https://flowgraph-web.fbw-es.com"


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser for headless workflow execution."""
    parser = argparse.ArgumentParser(description="Inspect or execute FlowGraph workflows.")
    commands = parser.add_subparsers(dest="command", required=True)

    inspect_parser = commands.add_parser(
        "inspect", help="print workflow inputs and outputs; add --full for the graph"
    )
    inspect_parser.add_argument("workflow", type=str, help="workflow JSON file")
    inspect_parser.add_argument(
        "--full", "-f", action="store_true", help="include the full workflow graph"
    )

    run_parser = commands.add_parser("run", help="execute a workflow without opening the UI")
    run_parser.add_argument("workflow", type=str, help="workflow JSON file")
    run_parser.add_argument(
        "--workspace", type=Path, help="workspace directory for Workspace File nodes"
    )
    run_parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="print execution state and node output summaries to stderr; show live node stdout/stderr",
    )
    for command_parser in (inspect_parser, run_parser):
        command_parser.add_argument(
            "--input",
            "-i",
            action="append",
            default=[],
            metavar="NAME=VALUE",
            help="set a published workflow input; JSON values are decoded when possible",
        )
        command_parser.add_argument(
            "--json-input",
            action="append",
            default=[],
            type=Path,
            metavar="FILE",
            help="load published inputs in --json-output format (repeatable; --input wins)",
        )
        command_parser.add_argument(
            "--override",
            action="append",
            default=[],
            metavar="NODE-ID.PARAMETER=VALUE",
            help="override a node parameter for this invocation",
        )
    run_parser.add_argument(
        "--json-output",
        type=str,
        metavar="FILE",
        help="write public workflow outputs as JSON to FILE",
    )
    serve_parser = commands.add_parser(
        "serve", help="start the authenticated execution API (loopback by default)"
    )
    serve_parser.add_argument(
        "--workspace", type=Path, required=True, help="existing workspace directory"
    )
    serve_parser.add_argument(
        "--port", type=int, default=8765, help="local server port (default: 8765)"
    )
    serve_parser.add_argument(
        "--host", default="127.0.0.1", help="IPv4 listening address (default: 127.0.0.1)"
    )
    serve_parser.add_argument(
        "--public-url",
        help="HTTPS backend origin exposed by a reverse proxy; preserve its Host header",
    )
    serve_parser.add_argument(
        "--allow-origin",
        action="append",
        default=None,
        help=(
            f"allow an HTTPS editor origin (default: {DEFAULT_EDITOR_ORIGIN}); "
            "repeatable; explicit values replace the default; HTTP loopback allowed for development"
        ),
    )
    serve_parser.add_argument(
        "--execution-timeout",
        type=float,
        default=120,
        help="Advisory execution timeout in seconds; workers continue until completion or cancellation",
    )
    serve_parser.add_argument(
        "--allow-package-install",
        action="store_true",
        help="allow confirmed wheel installation into workspace/.flowgraph-packages (requires server extra)",
    )
    serve_parser.add_argument("--max-request-bytes", type=int, default=16 << 20)
    serve_parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="print server activity and node output summaries to stderr; forward worker stdout/stderr",
    )
    for command_parser in (inspect_parser, run_parser, serve_parser):
        command_parser.add_argument(
            "--plugin",
            action="append",
            default=[],
            type=Path,
            metavar="FILE.py",
            help="load trusted Python node definitions from FILE.py (repeatable; executes code)",
        )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Validate arguments and run a headless FlowGraph workflow command."""
    args = build_parser().parse_args(argv)
    try:
        if args.command == "serve":
            from flowgraph.server.http import LocalServer

            with LocalServer(
                args.workspace,
                port=args.port,
                host=args.host,
                public_url=args.public_url,
                execution_timeout=args.execution_timeout,
                max_request=args.max_request_bytes,
                verbose=args.verbose,
                plugins=args.plugin,
                allow_package_install=args.allow_package_install,
                allowed_origins=tuple(args.allow_origin)
                if args.allow_origin is not None
                else (DEFAULT_EDITOR_ORIGIN,),
            ) as server:
                print(f"Experimental FlowGraph API: {server.origin}", flush=True)
                print(f"Bearer token: {server.token}", flush=True)
                editor_origin = (
                    args.allow_origin[0] if args.allow_origin is not None else DEFAULT_EDITOR_ORIGIN
                )
                fragment = urlencode(
                    {"token": server.token, "backend": server.origin}
                    if args.public_url is not None
                    else {"token": server.token, "port": urlsplit(server.origin).port}
                )
                print(f"Open editor: {editor_origin}/#{fragment}", flush=True)
                print("Trusted workflows only; native Python is not sandboxed.", flush=True)
                if args.public_url is not None:
                    print(
                        "HTTPS proxy required: preserve Host; firewall the HTTP backend port. "
                        "This is a trusted single-user API, not a public multi-user service.",
                        flush=True,
                    )
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass
        elif args.command == "inspect":
            print(
                inspect_workflow(
                    args.workflow,
                    full=args.full,
                    inputs=parse_inputs(args.input, json_files=args.json_input),
                    overrides=parse_overrides(args.override),
                    plugins=args.plugin,
                )
            )
        else:
            workflow, result = execute_cli_workflow(
                args.workflow,
                inputs=parse_inputs(args.input, json_files=args.json_input),
                overrides=parse_overrides(args.override),
                plugins=args.plugin,
                verbose=args.verbose,
                workspace=args.workspace,
            )
            outputs = workflow_outputs(workflow, result)
            if args.json_output:
                write_json_output(outputs, args.json_output)
            else:
                print(format_workflow_outputs(outputs))
    except (OSError, ValueError, KeyError, WorkflowError, WorkflowCliError) as error:
        print(f"flowgraph: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
