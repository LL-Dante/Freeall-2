"""FREEALL2 mission 003: read-only local Windows CPU, memory and NVIDIA telemetry."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import subprocess
from collections.abc import Sequence
from pathlib import Path

CPU = ("powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
       "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
       "$ErrorActionPreference='Stop';"
       "$p=Get-CimInstance Win32_Processor | Select-Object Name,LoadPercentage,NumberOfCores,NumberOfLogicalProcessors;"
       "$o=Get-CimInstance Win32_OperatingSystem;"
       "@{cpu=@($p); os=$o.Caption; ram=@{total_kib=$o.TotalVisibleMemorySize;"
       "available_kib=$o.FreePhysicalMemory}} | ConvertTo-Json -Depth 4 -Compress")
GPU_FIELDS = ("index", "name", "driver_version", "memory.total", "memory.used", "temperature.gpu", "utilization.gpu")
GPU = ("nvidia-smi", "--query-gpu=" + ",".join(GPU_FIELDS), "--format=csv,noheader,nounits")
MAX_OUTPUT = 12000


def run(argv: Sequence[str]) -> dict:
    try:
        proc = subprocess.run(argv, capture_output=True, encoding="utf-8", errors="replace", timeout=30)
        return {
            "exit_code": proc.returncode,
            "stdout": proc.stdout[:MAX_OUTPUT].strip(),
            "stderr": proc.stderr[:MAX_OUTPUT].strip(),
            "truncated": len(proc.stdout) > MAX_OUTPUT or len(proc.stderr) > MAX_OUTPUT,
        }
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"exit_code": -1, "stdout": "", "stderr": type(exc).__name__, "truncated": False}


def num(value: str) -> float | int | None:
    try:
        parsed = float(value)
        if not (float("-inf") < parsed < float("inf")):
            return None
        return int(parsed) if parsed.is_integer() else parsed
    except ValueError:
        return None


def parse_gpu(data: str) -> list[dict]:
    rows = []
    for row in csv.reader(data.splitlines(), skipinitialspace=True):
        if len(row) == len(GPU_FIELDS):
            i, name, driver, total, used, temp, util = (v.strip() for v in row)
            rows.append({"index": num(i), "name": name, "driver_version": driver,
                         "memory_total_mib": num(total), "memory_used_mib": num(used),
                         "temperature_c": num(temp), "utilization_pct": num(util)})
    return rows


def collect() -> dict:
    result = {"timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
              "windows": None, "gpu": [], "errors": {}}
    win = run(CPU)
    if win["exit_code"] != 0:
        result["errors"]["windows_cim"] = "Windows telemetry unavailable"
    else:
        try:
            result["windows"] = json.loads(win["stdout"])
        except (ValueError, TypeError):
            result["errors"]["windows_cim"] = "Windows returned invalid JSON"
    gpu = run(GPU)
    if gpu["exit_code"] != 0:
        result["errors"]["nvidia_smi"] = "NVIDIA telemetry unavailable"
    else:
        result["gpu"] = parse_gpu(gpu["stdout"])
        if not result["gpu"]:
            result["errors"]["nvidia_smi"] = "NVIDIA returned no recognizable GPU rows"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="optionally save JSON to a new file")
    args = parser.parse_args()
    result = collect()
    payload = json.dumps(result, indent=2, ensure_ascii=True)
    if args.output:
        try:
            with args.output.open("x", encoding="utf-8") as file:
                file.write(payload + "\n")
        except OSError as exc:
            parser.error(f"could not write a new output file: {exc}")
    print(payload)


if __name__ == "__main__":
    main()
