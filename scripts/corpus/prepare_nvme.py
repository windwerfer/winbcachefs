#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""The NVMe test drive made ready for the 4K test on a real Windows PC (docs/real-windows-test.md).

  prepare_nvme.py WORK ORACLE NATIVE OUT [--dry-run]

Run it through scripts/realdev.sh prepare-nvme. Refuses unless the four partitions are the NVMe test
drive's (model, size, 4096-byte physical blocks, on USB, nothing mounted or stacked on it), prints what
it will ERASE and asks for it to be typed. Then each case of PLAN: ORACLE formats its partitions with a
corpus tree (and sets the passphrase of a locked one), the filesystem must hold what the case is named
for and have the drive's block size, and NATIVE (bcw built for Linux) reads it into OUT/CASE.tsv, which
must equal the generator's manifest. Nothing may write during that read: each partition's write counter
and the sha256 of its first and last GiB are the same before and after. OUT also gets README.txt (the
commands for Windows) and results.toml. --dry-run does the checks and prints the plan, nothing more.
"""

import datetime
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "real")]
import corpus  # noqa: E402
import manifest  # noqa: E402
import realdev  # noqa: E402
from bti.manifest import write_manifest  # noqa: E402

MODEL = "MZVLB256HAHQ"  # as .devcontainer/testdrive.sh knows the drive
DISK_SECTORS = 500118192  # its size in 512-byte sectors (256 GB)
PHYSICAL_BLOCK = 4096
SECTOR = 512
# Each case: a corpus row (realdev.FORMATS), the partitions it takes, what it is for. Four partitions for the four
# kinds the test needs, so zstd shares the encrypted one, as the corpus's encrypted-zstd row does.
PLAN = (
    ("dev-plain", ("nvme1",), "one device, the dev-bulk tree"),
    ("dev-replicas", ("nvme2", "nvme3"), "two devices, --replicas=2, the dev-bulk tree"),
    ("encrypted-zstd", ("nvme4",), "--encrypted, locked with the test passphrase, --compression=zstd"),
)
CONFIRM = "ERASE " + " ".join(n for _, names, _ in PLAN for n in names)
GIB = realdev.GIB


class Refused(Exception):
    pass


def read(path):
    with open(path) as f:
        return f.read().strip()


def mounted():
    """major:minor of every mounted filesystem's device (/proc/self/mountinfo)."""
    with open("/proc/self/mountinfo") as f:
        return {line.split()[2] for line in f}


def check_drive(devices, mounts):
    """The facts of the one disk @devices are partitions of; Refused unless it is the NVMe test drive
    and none of its partitions is mounted or held."""
    disks = {os.path.dirname(os.path.realpath(d.sys)) for d in devices}
    if len(disks) != 1:
        raise Refused("the partitions are on %d disks, not on one: %s" % (len(disks), sorted(disks)))
    disk = disks.pop()
    name = os.path.basename(disk)
    model = read(os.path.join(disk, "device", "model"))
    if model != MODEL:
        raise Refused("%s is a %r, not the NVMe test drive %s" % (name, model, MODEL))
    if "/usb" not in disk:
        raise Refused("%s is not on USB" % name)
    sectors = int(read(os.path.join(disk, "size")))
    if sectors != DISK_SECTORS:
        raise Refused("%s has %d sectors, the test drive %d" % (name, sectors, DISK_SECTORS))
    physical = int(read(os.path.join(disk, "queue", "physical_block_size")))
    if physical != PHYSICAL_BLOCK:
        raise Refused("%s has %d-byte physical blocks, not %d: no 4K test" % (name, physical, PHYSICAL_BLOCK))
    for part in sorted(os.listdir(disk)):
        sysdir = os.path.join(disk, part)
        if not os.path.exists(os.path.join(sysdir, "partition")):
            continue
        if read(os.path.join(sysdir, "dev")) in mounts:
            raise Refused("%s is mounted: nothing on this disk may be" % part)
        if os.listdir(os.path.join(sysdir, "holders")):
            raise Refused("%s is held by %s" % (part, os.listdir(os.path.join(sysdir, "holders"))))
    for d in devices:
        if d.size < 2 * GIB:
            raise Refused("%s has %d bytes, less than the 2 GiB that are hashed" % (d.path, d.size))
    return {"disk": name, "model": model, "bytes": sectors * SECTOR, "physical_block": physical,
            "logical_block": int(read(os.path.join(disk, "queue", "logical_block_size")))}


def plan_text(drive, cases):
    lines = ["This ERASES, on the NVMe test drive %s (%s, %.1f GiB, %d B logical, %d B physical blocks):"
             % (drive["model"], drive["disk"], drive["bytes"] / GIB, drive["logical_block"], drive["physical_block"])]
    for (row, _, what), devices in zip(PLAN, cases):
        for d in devices:
            lines.append("  %-20s %-6s %6.1f GiB  -> %s: %s" % (
                d.path, os.path.basename(os.path.realpath(d.sys)), d.size / GIB, row, what))
    lines.append("Everything on these partitions is lost; the rest of the drive is not touched.")
    return "\n".join(lines)


def block_size(native, devs, key):
    """The filesystem's block size in bytes, from show-super's "512" or "4.00k"."""
    r = corpus.run([native, "show-super", ":".join(devs)], secret=key)
    found = re.search(rb"^\s*block_size:\s+([0-9.]+)(k?)$", r.stdout, re.M)
    if r.returncode or not found:
        raise RuntimeError("show-super: exit %d, no block_size\n%s" % (r.returncode, r.stderr.decode(errors="replace")))
    return round(float(found.group(1)) * (1024 if found.group(2) else 1))


def prepare(row, devices, drive, work, oracle, native, out):
    """@row formatted on @devices and read back: its results and what failed."""
    spec, t = realdev.FORMATS[row], corpus.Tally()
    devs = [d.path for d in devices]
    d = os.path.join(work, row)
    os.makedirs(d, exist_ok=True)
    tree, generated, committed = realdev.generate(row, d)
    t.check(committed, "%s: the manifest is not the committed one" % row)
    realdev.checked(realdev.format_cmd(row, oracle, tree, ["--force"] + devs))
    opts = []
    if spec["locked"]:
        realdev.lock(oracle, devs)
        opts = ["--passphrase-file", os.path.join(d, "passphrase")]
        with open(opts[1], "wb") as f:
            f.write(corpus.PASSPHRASE)
    for dev in devices:
        dev.settle()
    p = corpus.Programs(corpus.Program([oracle]), corpus.Program([native], ":"), None, False)
    realdev.check_evidence(t, row, devs, p)
    size = block_size(native, devs, corpus.secret(row))
    t.check(size == drive["physical_block"], "%s: block size %d, not the drive's %d bytes" % (row, size, drive["physical_block"]))

    before = [dev.state(False) for dev in devices]
    got = manifest.of_bcw(native, ":".join(devs), opts)
    after = [dev.state(False) for dev in devices]
    diffs = manifest.differences(manifest.without_lost_found(generated), got)
    t.check(not diffs, "%s: %d differences from the generator: %s" % (row, len(diffs), diffs[:5]))
    unchanged = t.check(before == after, "%s: reading changed a partition: %s, then %s" % (row, before, after))
    write_manifest(got, os.path.join(out, row + ".tsv"))

    res = {"partitions": [os.path.basename(p) for p in devs], "block_size": size,
           "files": sum(e["kind"] == "f" for e in got.values()), "paths": len(got), "unchanged": unchanged,
           "checks": t.checks, "passes": t.passes}
    for k in before[0]:
        res[k + "_before"], res[k + "_after"] = [b[k] for b in before], [a[k] for a in after]
    return res, t.failures


def readme(drive, results):
    lines = ["NVMe test drive %s, prepared %s by scripts/realdev.sh prepare-nvme." % (
        drive["model"], datetime.date.today().isoformat()),
        "On Windows, in the kit folder, PowerShell as administrator. N is the number of the disk",
        "that test-real.ps1 lists as the Samsung MZVLB256 (%.1f GiB):" % (drive["bytes"] / GIB), ""]
    for row, names, what in PLAN:
        parts = ",".join(n[len("nvme"):] for n in names)
        locked = " -Encrypted" if realdev.FORMATS[row]["locked"] else ""
        lines.append("  .\\test-real.ps1 -Disk N -Partition %s%s -Manifest .\\nvme\\%s.tsv" % (parts, locked, row))
        lines.append("      %s; %d paths, block size %d" % (what, results[row]["paths"], results[row]["block_size"]))
    lines += ["", "The encrypted one's passphrase is the whole string:  test-only passphrase", ""]
    return "\n".join(lines)


def write_results(path, drive, results):
    with open(path, "w") as f:
        f.write("# Written by scripts/corpus/prepare_nvme.py (scripts/realdev.sh prepare-nvme); do not edit.\n")
        f.write("".join("%s = %s\n" % (k, realdev.toml(v)) for k, v in drive.items()))
        for row, res in results.items():
            f.write("\n[%s]\n" % row)
            f.writelines("%s = %s\n" % (k, realdev.toml(v)) for k, v in res.items())


def main(argv, partitions=realdev.partitions, ask=input, mounts=mounted):
    dry = "--dry-run" in argv
    args = [a for a in argv if a != "--dry-run"]
    if len(args) != 4 or len(argv) - len(args) > 1:
        print(__doc__, file=sys.stderr)
        return 2
    work, oracle, native, out = args
    try:
        cases = [partitions(len(names), list(names)) for _, names, _ in PLAN]
        drive = check_drive([d for devices in cases for d in devices], mounts())
    except (Refused, RuntimeError, OSError, ValueError) as e:
        print("prepare-nvme: refused: %s" % e, file=sys.stderr)
        return 1
    print(plan_text(drive, cases))
    for (row, _, _), devices in zip(PLAN, cases):
        tree = os.path.join(work, row, "tree")
        print("  format: " + subprocess.list2cmdline(realdev.format_cmd(row, oracle, tree, ["--force"] + [d.path for d in devices])))
    if dry:
        print("dry run: nothing written")
        return 0
    try:
        typed = ask("Type  %s  to go on: " % CONFIRM)
    except EOFError:
        typed = ""
    if typed.strip() != CONFIRM:
        print("prepare-nvme: not confirmed; nothing written", file=sys.stderr)
        return 1
    os.makedirs(out, exist_ok=True)
    results, failed = {}, False
    for (row, _, _), devices in zip(PLAN, cases):
        res, failures = prepare(row, devices, drive, work, oracle, native, out)
        results[row] = res
        print("%-16s %d of %d checks, %d paths, block size %d, unchanged %s" % (
            row, res["passes"], res["checks"], res["paths"], res["block_size"], corpus.ok(res["unchanged"])), flush=True)
        for f in failures[:20]:
            print("FAIL:", f)
        failed |= bool(failures)
    write_results(os.path.join(out, "results.toml"), drive, results)
    with open(os.path.join(out, "README.txt"), "w") as f:
        f.write(readme(drive, results))
    print("prepare-nvme: %s, manifests in %s" % ("FAIL" if failed else "ok", out))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
