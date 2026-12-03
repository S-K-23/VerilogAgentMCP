import csv
from collections import defaultdict
from pathlib import Path

from bench import get_spec, build_prompt, ask_ollama, extract_verilog, run_testbench

ROOT = Path(__file__).parent
MODELS = ["llama3.2", "qwen3.6"]
MODULES = ["alu", "counter", "mux", "seq_detect"]
TRIALS = 5
TEMP = 0.2


def main():
    passes = defaultdict(int)

    with open(ROOT / "results.csv", "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["model", "module", "trial", "status", "tokens_in", "tokens_out", "seconds"])

        for model in MODELS:
            for module in MODULES:
                prompt = build_prompt(get_spec(module))

                for trial in range(1, TRIALS + 1):
                    reply, tokens_in, tokens_out, seconds = ask_ollama(model=model, prompt=prompt, temp=TEMP)
                    seconds = round(seconds, 2)
                    status, _ = run_testbench(module, extract_verilog(reply))

                    out_path = ROOT / "outputs" / model.replace(":", "_") / f"{module}_{trial}.txt"
                    out_path.parent.mkdir(parents=True, exist_ok=True)
                    out_path.write_text(reply)

                    writer.writerow([model, module, trial, status, tokens_in, tokens_out, seconds])
                    f.flush()

                    if status == "PASS":
                        passes[(model, module)] += 1
                    print(f"{model} | {module} | trial {trial} | {status} | Time: {seconds}s")

    print()
    print(f"{'model':<20}" + "".join(f"{m:>12}" for m in MODULES))
    for model in MODELS:
        print(f"{model:<20}" + "".join(f"{passes[(model, m)]}/{TRIALS}".rjust(12) for m in MODULES))


if __name__ == "__main__":
    main()