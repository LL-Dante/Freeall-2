"""FREEALL2 mission 002: report platform and optional ACPI thermal zones."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from mission003.monitor_hardware import collect, run

THERMAL = ("powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
           "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
           "$ErrorActionPreference='Stop';"
           "$zones=@(Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature |"
           "ForEach-Object { @{temperature_c=[Math]::Round($_.CurrentTemperature/10.0-273.15,1)} });"
           "ConvertTo-Json -InputObject $zones -Compress")


def snapshot() -> dict:
    report = collect()
    thermal = run(THERMAL)
    report["acpi_thermal_zones"] = None
    report["thermal_note"] = "ACPI zone readings are not necessarily CPU temperatures."
    if thermal["exit_code"] == 0:
        try:
            data = json.loads(thermal["stdout"])
            if not isinstance(data, list):
                raise ValueError
            report["acpi_thermal_zones"] = data
        except ValueError:
            report["errors"]["thermal_zones"] = "Windows returned invalid thermal JSON"
    else:
        report["errors"]["thermal_zones"] = "ACPI thermal zones unavailable"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    text = json.dumps(snapshot(), ensure_ascii=True, indent=2)
    if args.output:
        try:
            with args.output.open("x", encoding="utf-8") as file:
                file.write(text + "\n")
        except OSError as exc:
            parser.error(f"could not write a new output file: {exc}")
    print(text)


if __name__ == "__main__":
    main()
