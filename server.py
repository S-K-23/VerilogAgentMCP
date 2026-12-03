from typing import TypedDict

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from bench import ROOT, get_spec as read_spec, build_prompt, ask_ollama, extract_verilog, run_testbench as simulate

mcp = MCPServer("verilog-tools")


class SimResult(TypedDict):
    status: str
    output: str


class GenerateResult(TypedDict):
    code: str
    status: str
    output: str


def check_module(module):
    if not (ROOT / "specs" / f"{module}.txt").exists():
        raise ToolError(f"Unknown module '{module}'. Use one of: {', '.join(list_modules())}")


@mcp.tool()
def list_modules() -> list[str]:
    """List the Verilog modules that have a spec and a testbench."""
    return sorted(p.stem for p in (ROOT / "specs").glob("*.txt"))


@mcp.tool()
def get_spec(module: str) -> str:
    """Return the plain-English spec for a module. module is one of the names from list_modules."""
    check_module(module)
    return read_spec(module)


@mcp.tool()
def run_testbench(module: str, verilog_code: str) -> SimResult:
    """Simulate verilog_code against the testbench for a module.

    module is one of the names from list_modules. verilog_code is one complete
    Verilog module whose name and ports match the spec. Returns a status
    (PASS, FAIL, COMPILE_ERROR, TIMEOUT or NO_CODE) and the simulator output.
    """
    check_module(module)
    status, output = simulate(module, verilog_code)
    return {"status": status, "output": output[-3000:]}


@mcp.tool()
def generate_and_test(module: str, model: str = "qwen3.6") -> GenerateResult:
    """Ask a local Ollama model to write a module from its spec, then run the testbench on it.

    module is one of the names from list_modules. model is an Ollama model tag.
    Returns the generated code, the status and the simulator output.
    """
    check_module(module)
    reply = ask_ollama(model=model, prompt=build_prompt(read_spec(module)), temp=0.2)[0]
    code = extract_verilog(reply)
    status, output = simulate(module, code)
    return {"code": code or reply, "status": status, "output": output[-3000:]}


if __name__ == "__main__":
    mcp.run()
