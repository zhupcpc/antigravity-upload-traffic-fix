#!/usr/bin/env python3
"""
macOS 5-second per-process upload traffic monitor (zero third-party dependencies).
Uses built-in `nettop` to detect background processes silently burning upload bandwidth.
"""

import subprocess
import sys
import time


def snapshot_bytes_out() -> dict[str, int]:
    proc = subprocess.run(
        ["nettop", "-P", "-L", "1", "-J", "bytes_in,bytes_out"],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 or "NStatManagerCreate failed" in proc.stderr:
        sys.stderr.write(
            "Error: failed to run nettop. Please run this script directly in macOS Terminal.\n"
        )
        sys.exit(1)

    result: dict[str, int] = {}
    for line in proc.stdout.splitlines()[1:]:
        parts = line.split(",")
        if len(parts) >= 3 and parts[2].isdigit():
            result[parts[0]] = int(parts[2])
    return result


def main() -> None:
    duration = 5
    print(f"Sampling macOS per-process upload traffic for {duration} seconds...")
    s1 = snapshot_bytes_out()
    time.sleep(duration)
    s2 = snapshot_bytes_out()

    diffs = sorted(
        [(s2.get(k, 0) - s1.get(k, 0), k, s2.get(k, 0)) for k in s2],
        reverse=True,
    )

    print(f"\nTop upload delta in {duration}s:")
    printed = 0
    for diff, name, total in diffs[:10]:
        if diff > 0:
            rate_kbps = diff / 1024 / duration
            print(
                f"  {name:26s} +{diff / 1024:8.1f} KB  "
                f"({rate_kbps:6.1f} KB/s)  [session total: {total / 1048576:7.1f} MB]"
            )
            printed += 1

    if printed == 0:
        print("  0 KB uploaded across all processes.")


if __name__ == "__main__":
    main()
