import asyncio

from mcp import Client

from bench import ROOT
from server import mcp


def call(tool, args=None):
    async def go():
        async with Client(mcp) as client:
            result = await client.call_tool(tool, args or {})
            return result.structured_content
    return asyncio.run(go())


def test_list_modules():
    assert call("list_modules")["result"] == ["alu", "counter", "mux", "seq_detect"]


def test_get_spec():
    assert call("get_spec", {"module": "mux"})["result"] == (ROOT / "specs" / "mux.txt").read_text()


def test_reference_designs_pass():
    for module in ["alu", "counter", "mux", "seq_detect"]:
        code = (ROOT / "rtl" / f"{module}.v").read_text()
        assert call("run_testbench", {"module": module, "verilog_code": code})["status"] == "PASS"


def test_broken_design_fails():
    code = (ROOT / "rtl" / "counter.v").read_text().replace("count == 9", "count == 10")
    assert call("run_testbench", {"module": "counter", "verilog_code": code})["status"] == "FAIL"


def test_garbage_is_compile_error():
    assert call("run_testbench", {"module": "mux", "verilog_code": "not verilog"})["status"] == "COMPILE_ERROR"


def test_unknown_module_gives_clear_error():
    async def go():
        async with Client(mcp) as client:
            result = await client.call_tool("get_spec", {"module": "adder"})
            return result.is_error, result.content[0].text
    is_error, message = asyncio.run(go())
    assert is_error and "Unknown module 'adder'" in message
