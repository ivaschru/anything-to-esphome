#!/usr/bin/env python3
"""Build a keyless CGS1 update from Git. No device, owner profile or Qt input.

Use the port's isolated SDK with the two pinned patches and ARM OpenSSL
already built. Each profile has a fresh Git snapshot and its own generated
build tree. Only the three checked public templates go to the data tag.
"""
import argparse
import base64
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PORT = ROOT / "ports/monitor1"
sys.path.insert(0, str(PORT))
sys.path.insert(0, str(ROOT / "custom_components/qingping_esphome"))
import build_candidate as builder
import monitor1_template as template


def build(line, revision, output):
    if (Path(sys.prefix).resolve() != (PORT / ".venv").resolve()
            or importlib.metadata.version("esphome") != "2026.10.1"
            or importlib.metadata.version("ziglang") != "0.14.1"):
        raise ValueError("Use the pinned, patched Monitor 1 SDK")
    os.umask(0o077)
    output.mkdir(parents=True, exist_ok=False)
    source, commit, source_hashes = builder.snapshot(output, revision)
    home = source / "build"
    home.mkdir()
    # Share only the pinned toolchain and the two public dependency trees
    # between S8 and SCD40. All device-dependent inputs are generated here.
    (source / ".venv").symlink_to(PORT / ".venv", target_is_directory=True)
    for name in ("openssl-arm", "openssl-3.5.9"):
        (home / name).symlink_to(PORT / "build" / name, target_is_directory=True)
    env = dict(os.environ, CC=str(source / "zig-cc"), CXX=str(source / "zig-cxx"),
               AR=str(source / "zig-ar"), RANLIB=str(source / "zig-ranlib"),
               ESPHOME_DEFAULT_COMPILE_PROCESS_LIMIT="1", CMAKE_BUILD_PARALLEL_LEVEL="1")
    profile = {"co2_type": template.PROFILES[line], "node_name": "cgs1-public",
               "friendly_name": "CGS1 Public", "api_mac": "02:00:00:00:00:01"}
    actual, version = builder.release_line(source, profile)
    if actual != line:
        raise ValueError("Hardware mapping mismatch")
    # ESPHome validates its YAML before the generated C++ binding step.
    # This public fixture is removed before compilation of both programs.
    dummy = bytes(range(32))
    (source / "secrets.yaml").write_text("api_encryption_key: " + json.dumps(base64.b64encode(dummy).decode()) + "\n")
    header = source / "device_profile_generated.h"
    programs = {}
    for role in template.ROLES:
        identity = template.identity(line, version, role)
        header.write_text("#pragma once\n#define CGS1_TEMPLATE_ID " + json.dumps(identity) + "\n")
        target = output / role
        if role == "guardian-program":
            command = [source / "zig-cxx", "-std=c++17", "-Os", "-Wall", "-Wextra", "-Werror",
                       "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections", "-include" + str(header),
                       "-DCGS1_FULL_HARD_RUNTIME_MS=0", source / "supervisor_guardian_main.cpp", "-lcrypto", "-o", target]
        else:
            if role == "native-program":
                (home / "full-native-release.yaml").write_text('substitutions:\n  guardian_sha256: "' + "a"*64 + '"\n')
                yaml, components = "native-ui-full-durable.yaml", ("cgs1_panel", "cgs1_source")
            else:
                pins = {k: {"size": v["size"], "sha256": ("a" if k == "guardian-program" else "b") * 64}
                        for k, v in programs.items()}
                (home / "release-runtime-manifest.yaml").write_text(json.dumps(pins))
                yaml, components = "stock-bridge-release.yaml", ("cgs1_full_runtime",)
            config = builder.configuration(source, profile, yaml, role, components)
            command = [source / ".venv/bin/python", source / "compile_shared.py", role, config]
        print("Building", line, version, role, flush=True)
        subprocess.run(command, cwd=source, env=env, check=True)
        if role != "guardian-program":
            shutil.copyfile(home / role / ".pioenvs" / profile["node_name"] / "program", target)
        programs[role] = builder.program_spec(target)
        body = target.read_bytes()
        template.field_offset(body, line, version, role)
        if any(str(path).encode() in body for path in (PORT, source, Path.home())):
            raise ValueError("A shared program contains a build-host path")
        if role != "guardian-program" and (b"cgs1-public" in body or b"CGS1 Public" in body):
            raise ValueError("Generated host identity was not completely replaced")
    if any(builder.pm.digest(source / name) != expected for name, expected in source_hashes.items()):
        raise ValueError("Source snapshot changed during build")
    report = {"format": template.FORMAT, "profile": line, "version": version,
              "port_tree": subprocess.check_output(["git", "rev-parse", commit + ":ports/monitor1"],
                                                   cwd=ROOT, text=True).strip(),
              "built_from": commit, "programs": programs}
    (output / "templates.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=template.PROFILES, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    build(args.profile, args.source_commit, args.output.resolve())
