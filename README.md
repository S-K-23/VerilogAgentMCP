# VerilogAgentMCP

How often can a local LLM write correct Verilog from a plain-English spec? This project measures it, and exposes the same simulation tools to AI assistants through an MCP server so they can check their own hardware code.

It has three parts:

1. **Reference designs and testbenches.** Four modules (mux, decade counter, 8-bit ALU, 1011 sequence detector) with self-checking testbenches, written by hand.
2. **An evaluation harness.** Each model gets the same spec and prompt, and its code is compiled and simulated against the testbench. Every run is logged to `results.csv`, with the raw reply saved to `outputs/`.
3. **An MCP server.** It exposes the specs and testbenches as tools, so an assistant like Claude can write a module and verify it in simulation before answering.

## Results

Two local models through Ollama, 4 modules, 5 trials each, temperature 0.2, identical prompts.

| Model | mux | counter | alu | seq_detect | **Total** |
|---|---|---|---|---|---|
| `llama3.2` | 1/5 | 0/5 | 0/5 | 0/5 | **1/20 (5%)** |
| `qwen3.6` | 5/5 | 5/5 | 4/5 | 4/5 | **18/20 (90%)** |

| Model | PASS | FAIL | COMPILE_ERROR | NO_CODE | Avg time per run | Avg output tokens per run |
|---|---|---|---|---|---|---|
| `llama3.2` | 1 | 4 | 3 | 12 | 2.0 s | 172 |
| `qwen3.6` | 18 | 1 | 1 | 0 | 67.0 s | 3,737 |

Times are from an Apple Silicon Mac and will differ on other hardware. Rerunning every saved reply through the testbenches reproduces all 40 recorded statuses.

## What the failures show

I read all 21 failing replies and grouped them by cause. That says more than the pass rate alone.

**llama3.2: mostly formatting and misreading, not hardware logic**
- **All 12 NO_CODE replies started with `Module`, capitalised.** Verilog keywords are case-sensitive, so this isn't valid Verilog, and 7 of the 12 also stopped before `endmodule`. Three mux replies were only the port list, with no body.
- **Would a more forgiving extractor change the result?** I lowercased `Module` and added a missing `endmodule` to all 12. Only one more reply passed (mux), giving 2/20. The strict extractor isn't what's holding the score down.
- **The counter ignored the spec's "wrap from 9 to 0".** Three of the four failing replies were identical plain binary counters that count to 15. The fourth wrapped at 12. A fifth reply didn't compile because it used `elsif`, which isn't Verilog.
- **All 5 sequence-detector replies declared `din` as a 4-bit bus** (`input din[3:0]`), treating a serial bit stream as a parallel input, though the spec says every port is 1 bit.
- **The ALU replies assigned single bits of `y` with unrelated logic,** put `case` statements outside any `always` block, and used SystemVerilog syntax (`int i`, `i++`) despite the prompt asking for Verilog-2001.

**qwen3.6: two failures, both classic hardware mistakes**
- **ALU, trial 5 (COMPILE_ERROR):** the logic was correct, but it declared `y` and `zero` in the port list and again as `reg` inside the module. That double declaration is illegal with this port style.
- **Sequence detector, trial 3 (FAIL):** after seeing `101`, an incoming `0` sent the machine back to the start instead of to the `10` state, so it missed overlapping matches such as `1011011`. The testbench caught it because its reference model is the history of the last 4 bits, not a copy of the state machine's logic.

**Cost**
- qwen3.6 took about 33 times longer per run than llama3.2 (67 s vs 2 s) and produced about 22 times more output tokens.
- Its saved replies add up to roughly 2,200 tokens (estimated at 4 characters per token), against 74,743 output tokens counted. So about 97% of its output never appears in the reply, which is consistent with it being a reasoning model that thinks before answering.
- The hardest modules cost the most: qwen3.6 averaged 104 s on the sequence detector and 89 s on the ALU, against 29 s on the mux.

**Takeaway:** on these tasks, accuracy came with a large cost in time and tokens. The small general model's failures were mostly about following instructions (output format, port widths, the spec's wrap rule), while the larger model's two failures were the same mistakes a person learning Verilog makes.

## How the evaluation works

For each model, module and trial:

1. `get_spec` reads `specs/<module>.txt`, which states the module name, every port with its width, and the exact behaviour.
2. `build_prompt` wraps the spec in fixed instructions: one module, plain Verilog-2001, exact ports, code only.
3. `ask_ollama` sends it to the model, with the same system prompt and temperature (0.2) for every model, and records input tokens, output tokens and time.
4. `extract_verilog` takes the text from `module` to `endmodule`.
5. `run_testbench` compiles the code with the testbench using Icarus Verilog, in a fresh temporary folder, then runs it with a 10-second timeout.

Each run gets one status:

| Status | Meaning |
|---|---|
| `PASS` | The testbench printed a line that is exactly `PASS` |
| `FAIL` | It compiled and ran, but the testbench found wrong outputs |
| `COMPILE_ERROR` | Icarus Verilog rejected the code |
| `TIMEOUT` | The simulation didn't finish within 10 seconds |
| `NO_CODE` | The reply contained no `module … endmodule` |

## The testbenches

Each testbench checks the design against an independent reference model and prints `PASS` or `FAIL`.

| Module | How it's tested |
|---|---|
| mux | All 8 input combinations |
| counter | 300 clock cycles with random enable and occasional reset, compared with a model of the four counting rules |
| alu | 14 hand-picked corner cases (overflow, underflow, equal inputs, shift by 0 and 7, the unused opcode) plus 2,000 random tests |
| seq_detect | The overlap example `1011011`, then 2,000 random bits (about 2/3 ones) with occasional reset, compared with a 4-bit history of recent bits |

Every testbench was checked against deliberately broken designs, such as a counter that wraps at 10, an ALU with `&&` instead of `&`, or a detector without overlap, to confirm it reports FAIL.

## MCP server

`server.py` exposes four tools:

| Tool | What it does |
|---|---|
| `list_modules` | Lists the modules that have a spec and testbench |
| `get_spec(module)` | Returns the spec text |
| `run_testbench(module, verilog_code)` | Simulates any code against the module's testbench and returns the status and simulator output |
| `generate_and_test(module, model)` | Asks an Ollama model for the module, then tests it |

`run_testbench` is the useful one for an assistant: it can write Verilog, test it, read the failures and fix its code before showing you anything. An unknown module name returns an error listing the valid names, so the assistant can correct itself.

**Try it in the MCP Inspector:**
```bash
mcp dev server.py
```

**Use it from Claude's desktop app:** in Settings → Developer → Edit Config, add:
```json
{
  "mcpServers": {
    "verilog-tools": {
      "command": "/full/path/to/python",
      "args": ["/full/path/to/VerilogAgentMCP/server.py"]
    }
  }
}
```
Restart the app, then try: *"Write a seq_detect module from its spec and check it with run_testbench before showing me."*

## Setup

You need:
- [Icarus Verilog](https://steveicarus.github.io/iverilog/) (`brew install icarus-verilog` on macOS)
- Python 3.10 or newer
- [Ollama](https://ollama.com), with the models you want to test pulled
- The Python packages: `pip install "mcp[cli]" ollama pytest`

**Run one testbench by hand:**
```bash
iverilog -o sim tb/tb_counter.v rtl/counter.v && vvp sim
```

**Run the evaluation:** set `MODELS`, `MODULES`, `TRIALS` and `TEMP` at the top of `eval.py`, then run
```bash
python eval.py
```
This overwrites `results.csv` and `outputs/`, so commit or copy earlier results first. The full run here took about 23 minutes, almost all of it qwen3.6.

**Run the tests:**
```bash
pytest -q
```

## Project layout

```
rtl/           reference designs
tb/            self-checking testbenches (tb_<module>.v)
specs/         plain-English specs given to the models
bench.py       shared functions: spec, prompt, Ollama call, extraction, simulation
eval.py        models × modules × trials → results.csv and outputs/
server.py      MCP server
tests/         pytest tests
outputs/       every raw model reply, by model
results.csv    one row per run
```

## Limitations

- **Small sample:** 5 trials per module and two models. The pass rates show a clear gap, but they aren't precise estimates.
- **One temperature (0.2) and one prompt.** Different settings could change the results.
- **Small designs.** Real hardware modules are far larger, and these four are common textbook examples a model may have seen in training.
- **The testbenches use random stimulus,** so apart from the mux they don't prove a design correct. They were checked against deliberately broken designs, but a bug they miss is possible.
- **No check yet that generated code can't print `PASS` itself,** for example with `$display` in an `initial` block. None of the saved replies try this.

## Next steps

- Add GitHub Actions CI to run the testbenches and tests on every push
- Reject generated code that contains `$display` or `initial` blocks
- More trials, more models, and a comparison across temperatures
- Let the model see testbench failures and retry, and measure how much that helps
