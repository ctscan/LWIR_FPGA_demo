#!/usr/bin/env python3
"""
LWIR Shutterless FPGA (Demo / Compiled-Core Package) — Automated Full-Chip Verification Runner

Simulates `lwir_fpga_top` with `lwir_fpga_core` (and all 21 submodules beneath it)
linked as a pre-compiled Verilator DPI-C protected module (`lib/liblwir_fpga_core_lib.{a,so}`).
Zero internal core RTL source files are required to run this verification suite.

Supports RTL simulators: verilator (default), ncverilog, vcs (with optional FST/VCD/FSDB waves).

Stages:
  1. Verilator -Wall Lint on open top-level wrappers + lwir_fpga_core DPI wrapper
  2. Vector generation + Bit-Exact Python Golden Model (Boson+ 640 & ATTO640D-04+)
  3. Full-Chip Top-Level Verification (`lwir_fpga_top` + compiled `lwir_fpga_core_lib`):
       - FLIR Boson+ 640 (640x512, 16-bit)
       - Lynred ATTO640D-04+ (640x480, 14-bit)
       - 11 Full-Chip hardware checks + Independent 0-LSB Python comparator sign-off
  4. Visual Comparison Export (Raw vs. Compiled-Core BPR vs. Full-Chip Display PNGs)
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

DEMO_ROOT = Path(__file__).resolve().parent.parent
RTL_DIR = Path("rtl")
LIB_DIR = Path("lib")
TB_DIR = Path("tb")
SIM_OUT = DEMO_ROOT / "sim_out"

SIM_CHOICES = ("verilator", "ncverilog", "vcs")
DEFAULT_WAVE_FORMAT = {
    "verilator": "fst",
    "ncverilog": "vcd",
    "vcs": "fsdb",
}
SUPPORTED_WAVE_FORMATS = {
    "verilator": ("fst", "vcd"),
    "ncverilog": ("vcd",),
    "vcs": ("fsdb", "vcd"),
}

LIB_NAME = "lwir_fpga_core_lib"
CORE_LIB_SV = LIB_DIR / f"{LIB_NAME}.sv"
CORE_LIB_A = LIB_DIR / f"lib{LIB_NAME}.a"
CORE_LIB_SO = LIB_DIR / f"lib{LIB_NAME}.so"

# Open top-level Artix-7 wrapper RTL + thin compiled-core wrapper (NO internal core RTL)
TOP_WRAPPER_RTL = [
    "lwir_clk_gen.v",
    "lwir_iobuf_quad.v",
    "lwir_mig_ddr3_wrap.v",
    "lwir_fpga_core.v",
    "lwir_fpga_top.v",
]


def _normalize_exec_cmd(cmd: list[str]) -> list[str]:
    """Run shebang-less wrapper scripts via bash so execve does not fail with ENOEXEC."""
    exe = shutil.which(cmd[0])
    if exe:
        try:
            with Path(exe).open("rb") as f:
                magic = f.read(4)
            if magic and not magic.startswith(b"\x7fELF") and not magic.startswith(b"#!"):
                return ["bash", exe] + cmd[1:]
        except OSError:
            pass
    return cmd


def run_cmd(
    cmd: list[str],
    title: str,
    env: dict[str, str] | None = None,
    check_sim_output: bool = False,
) -> None:
    print(f"\n>>> {title}")
    print("    $ " + " ".join(cmd))
    exec_cmd = _normalize_exec_cmd(cmd)
    if not check_sim_output:
        res = subprocess.run(exec_cmd, cwd=DEMO_ROOT, env=env)
        if res.returncode != 0:
            print(f"[ERROR] Step failed with exit code {res.returncode}: {title}")
            sys.exit(res.returncode)
        return

    fail_markers = ("[FAIL]", "[TB][FAIL]", "[TB][FATAL]", "Failed to load FSDB dumper")
    matched_fails: list[str] = []
    proc = subprocess.Popen(
        exec_cmd,
        cwd=DEMO_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        sys.stdout.write(line)
        if any(marker in line for marker in fail_markers):
            if len(matched_fails) < 5:
                matched_fails.append(line.strip())
    rc = proc.wait()
    if rc != 0:
        print(f"[ERROR] Step failed with exit code {rc}: {title}")
        sys.exit(rc)
    if matched_fails:
        print(f"[ERROR] Simulation reported failure markers despite exit code 0: {title}")
        for m in matched_fails:
            print(f"        -> {m}")
        sys.exit(1)


def _extract_shell_exports(script_path: Path, keys: set[str], depth: int = 0) -> dict[str, str]:
    if depth > 2:
        return {}
    found: dict[str, str] = {}
    try:
        if not script_path.is_file() or script_path.stat().st_size > 65536:
            return {}
        raw = script_path.read_bytes()
        if raw.startswith(b"\x7fELF"):
            return {}
        text = raw.decode("utf-8", errors="ignore")
    except OSError:
        return {}

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        src_m = re.match(r"^(?:\.|source)\s+['\"]?([^'\"\s#]+)", stripped)
        if src_m:
            found.update(_extract_shell_exports(Path(src_m.group(1)), keys, depth + 1))
            continue
        exp_m = re.match(r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*['\"]?([^'\"\s#]+)", stripped)
        if exp_m and exp_m.group(1) in keys:
            found[exp_m.group(1)] = exp_m.group(2)
    return found


def _detect_vcs_yyyymm(vcs_env: dict[str, str] | None = None) -> str | None:
    vcs_home = (vcs_env or os.environ).get("VCS_HOME", "")
    m = re.search(r"(\d{4})\.(\d{2})", vcs_home)
    if m:
        return f"{m.group(1)}{m.group(2)}"
    return None


def resolve_vcs_wrapper_env(base_env: dict[str, str] | None = None) -> dict[str, str] | None:
    vcs_bin = shutil.which("vcs")
    if not vcs_bin:
        return base_env
    exports = _extract_shell_exports(
        Path(vcs_bin), {"VCS_HOME", "LM_LICENSE_FILE", "SNPSLMD_LICENSE_FILE"}
    )
    if not exports:
        return base_env
    env = (base_env or os.environ).copy()
    env.update(exports)
    return env


def resolve_vcs_fsdb_pli(
    verdi_home_arg: str | None = None,
    vcs_env: dict[str, str] | None = None,
) -> tuple[list[str], dict[str, str] | None]:
    candidates: list[Path] = []
    explicit = False
    if verdi_home_arg:
        candidates.append(Path(verdi_home_arg))
        explicit = True
    else:
        for env_var in ("VERDI_HOME", "NOVAS_HOME"):
            val = os.environ.get(env_var)
            if val:
                candidates.append(Path(val))
        verdi_bin = shutil.which("verdi")
        if verdi_bin:
            verdi_path = Path(verdi_bin)
            candidates.append(verdi_path.resolve().parent.parent)
            exports = _extract_shell_exports(verdi_path, {"VERDI_HOME", "NOVAS_HOME"})
            for val in exports.values():
                candidates.append(Path(val))

    vcs_yyyymm = _detect_vcs_yyyymm(vcs_env)
    arch_subdirs = ("LINUX64", "linux64", "LINUXAMD64", "LINUX")

    def find_pli_dir(base: Path) -> Path | None:
        for sub in arch_subdirs:
            pli_dir = base / "share" / "PLI" / "VCS" / sub
            if (pli_dir / "novas.tab").is_file() and (pli_dir / "pli.a").is_file():
                return pli_dir
        return None

    def supports_vcs_ver(pli_dir: Path) -> bool:
        if not vcs_yyyymm:
            return True
        if (pli_dir / f"libsscore_vcs{vcs_yyyymm}.so").exists():
            return True
        return not any(pli_dir.glob("libsscore_vcs*.so"))

    # Expand search with sibling Verdi versions when auto-detecting so we match VCS version
    search_bases: list[Path] = []
    seen: set[Path] = set()
    for base in candidates:
        if base not in seen:
            search_bases.append(base)
            seen.add(base)

    def _verdi_sort_key(path: Path) -> tuple[int, int, str]:
        m = re.search(r"(\d{4})\.?(\d{2})", path.name)
        return (int(m.group(1)), int(m.group(2)), path.name) if m else (0, 0, path.name)

    if not explicit and vcs_yyyymm:
        for base in list(search_bases):
            parent = base.parent
            if parent.is_dir():
                try:
                    for sib in sorted(parent.iterdir(), key=_verdi_sort_key, reverse=True):
                        if sib.is_dir() and not sib.is_symlink() and sib not in seen:
                            search_bases.append(sib)
                            seen.add(sib)
                except OSError:
                    pass

    fallback_pli: Path | None = None
    for base in search_bases:
        pli_dir = find_pli_dir(base)
        if pli_dir is None:
            continue
        if supports_vcs_ver(pli_dir):
            extra_env = (vcs_env or os.environ).copy()
            prev_ld = extra_env.get("LD_LIBRARY_PATH", "")
            extra_env["LD_LIBRARY_PATH"] = f"{pli_dir}:{prev_ld}" if prev_ld else str(pli_dir)
            return (
                [
                    "-debug_access+all",
                    "-P",
                    str(pli_dir / "novas.tab"),
                    str(pli_dir / "pli.a"),
                    "+define+DUMP_FSDB",
                ],
                extra_env,
            )
        if fallback_pli is None:
            fallback_pli = pli_dir

    if fallback_pli is not None:
        if vcs_yyyymm:
            print(
                f"[WARN] No Verdi PLI with libsscore_vcs{vcs_yyyymm}.so found; "
                f"falling back to {fallback_pli} (pass --verdi-home <path> to override)."
            )
        extra_env = (vcs_env or os.environ).copy()
        prev_ld = extra_env.get("LD_LIBRARY_PATH", "")
        extra_env["LD_LIBRARY_PATH"] = f"{fallback_pli}:{prev_ld}" if prev_ld else str(fallback_pli)
        return (
            [
                "-debug_access+all",
                "-P",
                str(fallback_pli / "novas.tab"),
                str(fallback_pli / "pli.a"),
                "+define+DUMP_FSDB",
            ],
            extra_env,
        )

    if explicit:
        print(f"[ERROR] Could not find share/PLI/VCS/<arch>/{{novas.tab,pli.a}} under --verdi-home={verdi_home_arg}")
        sys.exit(2)

    print(
        "[WARN] VERDI_HOME/NOVAS_HOME PLI not found; using VCS '-kdb -debug_access+all' "
        "for built-in FSDB support.\n"
        "       If VCS cannot resolve $fsdbDumpfile/$fsdbDumpvars, set VERDI_HOME or "
        "pass --verdi-home <path>."
    )
    return (["-kdb", "-debug_access+all", "+define+DUMP_FSDB"], vcs_env)


def resolve_ncverilog_exec() -> tuple[list[str], dict[str, str] | None]:
    exe = shutil.which("ncverilog")
    if not exe:
        return ["ncverilog"], None
    p = Path(exe)
    try:
        if p.is_file() and p.stat().st_size <= 65536:
            raw = p.read_bytes()
            if not raw.startswith(b"\x7fELF") and not Path("/lib/ld-linux.so.2").exists():
                text = raw.decode("utf-8", errors="ignore")
                m = re.search(r"^\s*(?:export\s+)?CDS_INST_DIR\s*=\s*['\"]?([^'\"\s#]+)", text, re.M)
                if m:
                    cds_dir = Path(m.group(1))
                    nc64 = cds_dir / "tools" / "bin" / "64bit" / "ncverilog"
                    if nc64.is_file():
                        env = os.environ.copy()
                        env["CDS_INST_DIR"] = str(cds_dir)
                        env["PATH"] = f"{nc64.parent}:{env.get('PATH', '')}"
                        lib_dirs = [
                            str(cds_dir / "tools" / "inca" / "lib" / "64bit"),
                            str(cds_dir / "tools" / "verilog" / "lib" / "64bit"),
                            str(cds_dir / "tools" / "lib" / "64bit"),
                        ]
                        prev_ld = env.get("LD_LIBRARY_PATH", "")
                        env["LD_LIBRARY_PATH"] = ":".join(lib_dirs + ([prev_ld] if prev_ld else []))
                        lic = re.search(
                            r"^\s*(?:export\s+)?LM_LICENSE_FILE\s*=\s*['\"]?([^'\"\s#]+)",
                            text,
                            re.M,
                        )
                        if lic and not env.get("LM_LICENSE_FILE"):
                            env["LM_LICENSE_FILE"] = lic.group(1)
                        return [str(nc64)], env
    except OSError:
        pass
    return ["ncverilog"], None


def _vcs_host_ldflags() -> list[str]:
    flags = ["-LDFLAGS", "-Wl,--no-as-needed"]
    gxx = shutil.which("g++")
    if gxx:
        try:
            res = subprocess.run([gxx, "-dumpversion"], capture_output=True, text=True, check=False)
            major = int(res.stdout.strip().split(".")[0])
            if major >= 6:
                flags = ["-LDFLAGS", "-no-pie"] + flags
            if major >= 10:
                flags += ["-LDFLAGS", "-fno-lto"]
        except (OSError, ValueError):
            pass
    return flags


def _prepend_ld_library_path(base_env: dict[str, str] | None, lib_dir: Path) -> dict[str, str]:
    env = (base_env or os.environ).copy()
    prev_ld = env.get("LD_LIBRARY_PATH", "")
    env["LD_LIBRARY_PATH"] = f"{lib_dir}:{prev_ld}" if prev_ld else str(lib_dir)
    return env


def _so_needs_libstdcxx(so_path: Path) -> bool:
    """Return True if the DPI .so dynamically depends on libstdc++.so.6."""
    readelf = shutil.which("readelf")
    if not readelf or not so_path.is_file():
        return False
    try:
        res = subprocess.run([readelf, "-d", str(so_path)], capture_output=True, text=True, check=False)
        return "Shared library: [libstdc++.so.6]" in res.stdout
    except OSError:
        return False


def _find_host_libstdcxx() -> str | None:
    """Locate the host system's modern libstdc++.so.6 (backward-compatible with legacy EDA tools)."""
    gxx = shutil.which("g++")
    if gxx:
        try:
            res = subprocess.run(
                [gxx, "-print-file-name=libstdc++.so.6"],
                capture_output=True,
                text=True,
                check=False,
            )
            cand = Path(res.stdout.strip())
            if cand.is_file():
                return str(cand.resolve())
        except OSError:
            pass
    for p in (
        Path("/usr/lib/x86_64-linux-gnu/libstdc++.so.6"),
        Path("/usr/lib64/libstdc++.so.6"),
        Path("/lib64/libstdc++.so.6"),
    ):
        if p.is_file():
            return str(p.resolve())
    return None


def build_compile_cmd(
    sim: str,
    build_root: Path,
    target_name: str,
    dump_wave: bool = False,
    wave_format: str = "fst",
    verdi_home: str | None = None,
) -> tuple[list[str], list[str], dict[str, str] | None]:
    """Build (compile_cmd, run_cmd_prefix, sim_env) linking the compiled lwir_fpga_core library."""
    obj_dir = build_root / (f"{target_name}_{wave_format}" if dump_wave else target_name)
    obj_dir.mkdir(parents=True, exist_ok=True)
    rtl_paths = [str(RTL_DIR / f) for f in TOP_WRAPPER_RTL]
    tb_path = str(TB_DIR / "tb_lwir_fpga_top_verify.v")
    abs_lib_dir = (DEMO_ROOT / LIB_DIR).resolve()
    top_module = "tb_lwir_fpga_top_verify"

    if sim == "verilator":
        trace_flags: list[str] = []
        if dump_wave:
            trace_flags = ["--trace-fst" if wave_format == "fst" else "--trace", "-DDUMP_WAVE"]
            if wave_format == "fst" and Path("/opt/homebrew/include/lz4.h").exists():
                trace_flags += ["-CFLAGS", "-I/opt/homebrew/include", "-LDFLAGS", "-L/opt/homebrew/lib"]
        compile_cmd = (
            [
                "verilator",
                "--binary",
                "--timing",
                "-j",
                "4",
                "-O3",
                "-Wno-WIDTHTRUNC",
                "-Wno-UNUSEDSIGNAL",
                "-Wno-WIDTHEXPAND",
                "-Wno-BLKSEQ",
                "-Mdir",
                str(obj_dir),
                "-Irtl",
                "-Ilib",
            ]
            + trace_flags
            + rtl_paths
            + [str(CORE_LIB_SV), str((DEMO_ROOT / CORE_LIB_A).resolve()), tb_path, "--top-module", top_module]
        )
        run_prefix = [str(obj_dir / f"V{top_module}")]
        return compile_cmd, run_prefix, None

    if sim == "vcs":
        simv_bin = obj_dir / f"simv_{top_module}"
        csrc_dir = obj_dir / "csrc"
        wave_flags: list[str] = []
        sim_env = resolve_vcs_wrapper_env()
        if dump_wave:
            if wave_format == "fsdb":
                wave_flags, sim_env = resolve_vcs_fsdb_pli(verdi_home, vcs_env=sim_env)
            else:
                wave_flags = ["-debug_access+all", "+define+DUMP_WAVE"]
        sim_env = _prepend_ld_library_path(sim_env, abs_lib_dir)
        compile_cmd = (
            [
                "vcs",
                "-full64",
                "-sverilog",
                "-timescale=1ns/1ps",
                "+incdir+rtl",
                "+incdir+lib",
                "-top",
                top_module,
                f"-Mdir={csrc_dir}",
                "-o",
                str(simv_bin),
                "-l",
                str(obj_dir / "compile.log"),
                "-LDFLAGS",
                f"-Wl,-rpath,{abs_lib_dir}",
            ]
            + _vcs_host_ldflags()
            + wave_flags
            + rtl_paths
            + [str(CORE_LIB_SV), tb_path]
        )
        run_prefix = [str(simv_bin), "-sv_lib", str(abs_lib_dir / f"lib{LIB_NAME}")]
        return compile_cmd, run_prefix, sim_env

    if sim == "ncverilog":
        lib_dir = obj_dir / "INCA_libs"
        wave_flags = ["+access+r", "+define+DUMP_WAVE"] if dump_wave else []
        nc_exec, nc_env = resolve_ncverilog_exec()
        nc_env = _prepend_ld_library_path(nc_env, abs_lib_dir)
        if _so_needs_libstdcxx(DEMO_ROOT / CORE_LIB_SO):
            host_stdcxx = _find_host_libstdcxx()
            if host_stdcxx:
                prev_preload = nc_env.get("LD_PRELOAD", "")
                if host_stdcxx not in prev_preload.split(":"):
                    nc_env["LD_PRELOAD"] = f"{host_stdcxx}:{prev_preload}" if prev_preload else host_stdcxx
        compile_cmd = (
            nc_exec
            + [
                "+nc64bit",
                "+sv",
                "+elaborate",
                f"+nclibdirname+{lib_dir}",
                "-l",
                str(obj_dir / "compile.log"),
                "+incdir+rtl",
                "+incdir+lib",
                "-top",
                top_module,
            ]
            + wave_flags
            + rtl_paths
            + [str(CORE_LIB_SV), tb_path]
        )
        run_prefix = nc_exec + [
            "+nc64bit",
            "-R",
            f"+nclibdirname+{lib_dir}",
            "-sv_lib",
            str(abs_lib_dir / f"lib{LIB_NAME}.so"),
            "-l",
            str(obj_dir / "sim.log"),
        ]
        return compile_cmd, run_prefix, nc_env

    raise ValueError(f"Unsupported simulator: {sim}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="LWIR Shutterless FPGA Demo — Compiled lwir_fpga_core Full-Chip Verification Runner"
    )
    parser.add_argument(
        "--sim",
        "--simulator",
        dest="sim",
        choices=SIM_CHOICES,
        default="verilator",
        help="RTL simulator backend: verilator (default), ncverilog, or vcs",
    )
    parser.add_argument(
        "--dump-wave",
        action="store_true",
        help="Dump full-chip lwir_fpga_top waveforms (top/core boundary signals; internal core is protected)",
    )
    parser.add_argument(
        "--wave-format",
        choices=("fst", "vcd", "fsdb"),
        default=None,
        help="Waveform format when --dump-wave is set (default: fst for verilator, fsdb for vcs, vcd for ncverilog)",
    )
    parser.add_argument(
        "--verdi-home",
        default=None,
        help="Optional Verdi/Novas installation path for VCS FSDB PLI",
    )
    parser.add_argument(
        "--skip-lint",
        action="store_true",
        help="Skip Stage 1 Verilator -Wall lint check on open wrapper RTL",
    )
    parser.add_argument(
        "--no-vis",
        action="store_true",
        help="Skip Stage 4 automatic Raw vs. Processed PNG visual comparison export",
    )
    parser.add_argument(
        "--include-1s",
        action="store_true",
        help="Also run 1-second continuous IR RAW sequence (60 frames @ 60 Hz, BPR=ON & BPR=OFF)",
    )
    args = parser.parse_args(argv)

    if args.wave_format is None:
        args.wave_format = DEFAULT_WAVE_FORMAT[args.sim]
    elif args.wave_format not in SUPPORTED_WAVE_FORMATS[args.sim]:
        supported = ", ".join(SUPPORTED_WAVE_FORMATS[args.sim])
        parser.error(
            f"--wave-format {args.wave_format} is not supported with --sim {args.sim} (supported: {supported})"
        )
    return args


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)

    if shutil.which(args.sim) is None:
        print(f"[ERROR] Simulator '{args.sim}' not found in PATH.")
        sys.exit(127)

    # Verify required pre-compiled artifacts exist in lib/
    required_artifacts = [CORE_LIB_SV, CORE_LIB_A if args.sim == "verilator" else CORE_LIB_SO]
    for art in required_artifacts:
        if not (DEMO_ROOT / art).is_file():
            print(f"[ERROR] Missing compiled core artifact: {DEMO_ROOT / art}")
            sys.exit(1)

    build_root = Path(f"/tmp/lwir_demo_{args.sim}_build")
    SIM_OUT.mkdir(parents=True, exist_ok=True)

    # 1. Lint open top-level wrappers + DPI wrapper
    if args.skip_lint:
        print("\n>>> 1. Verilator -Wall Lint: skipped (--skip-lint)")
    elif args.sim == "verilator" or shutil.which("verilator") is not None:
        run_cmd(
            [
                "verilator",
                "--lint-only",
                "-Wall",
                "-Irtl",
                "-Ilib",
            ]
            + [str(RTL_DIR / f) for f in TOP_WRAPPER_RTL]
            + [str(CORE_LIB_SV), "--top-module", "lwir_fpga_top"],
            "1. Verilator -Wall Lint: lwir_fpga_top + Compiled lwir_fpga_core DPI Wrapper",
        )
    else:
        print("\n>>> 1. Verilator -Wall Lint: skipped ('verilator' not found in PATH)")

    # 2. Generate Synthetic Sensor RAW Vectors & Bit-Exact Python Golden References
    run_cmd(
        ["python3", "scripts/gen_nuc_bpr_vectors.py", "--out-root", "vectors"],
        "2A. Generate Synthetic Sensor RAW Vectors (Boson+ 640 & ATTO640D-04+)",
    )
    run_cmd(
        ["python3", "scripts/lwir_golden_model.py", "--vectors-root", "vectors"],
        "2B. Run Bit-Exact Fixed-Point Python Golden Model",
    )

    # 3. Compile & Run FULL-CHIP Top-Level Verification Testbench (lwir_fpga_top + Compiled lwir_fpga_core)
    compile_cmd, top_run_prefix, top_env = build_compile_cmd(
        sim=args.sim,
        build_root=build_root,
        target_name="obj_demo_fpga_top",
        dump_wave=args.dump_wave,
        wave_format=args.wave_format,
        verdi_home=args.verdi_home,
    )
    run_cmd(
        compile_cmd,
        f"3A. Compile FULL-CHIP Demo Testbench ({args.sim}, lwir_fpga_top + Compiled lwir_fpga_core_lib"
        + (f", wave={args.wave_format}" if args.dump_wave else "")
        + ")",
        env=top_env,
    )

    top_cases = [
        (
            "Full-Chip Demo Boson+ 640 (640x512, 16b)",
            "vectors/boson_640x512_16b",
            512,
            0,
            24576,
            1500,
            "sim_out/top_boson_bpr.hex",
            "sim_out/top_boson_disp.hex",
            f"sim_out/lwir_fpga_top_demo_boson.{args.wave_format}",
        ),
        (
            "Full-Chip Demo ATTO640D-04+ (640x480, 14b)",
            "vectors/atto_640x480_14b",
            480,
            1,
            40960,
            500,
            "sim_out/top_atto_bpr.hex",
            "sim_out/top_atto_disp.hex",
            f"sim_out/lwir_fpga_top_demo_atto.{args.wave_format}",
        ),
    ]

    for label, vdir, h, s14, alpha, thr, out_bpr, out_disp, wave_out in top_cases:
        sim_cmd = top_run_prefix + [
            f"+VEC_DIR={vdir}",
            f"+HEIGHT={h}",
            f"+SENSOR_14B={s14}",
            f"+ALPHA={alpha}",
            f"+BPR_THRESH={thr}",
            f"+OUT_BPR_HEX={out_bpr}",
            f"+OUT_DISP_HEX={out_disp}",
        ]
        if args.dump_wave:
            sim_cmd.append(f"+WAVE_FILE={wave_out}")
        run_cmd(
            sim_cmd,
            f"3B. Simulate FULL-CHIP Demo ({args.sim}): {label}",
            env=top_env,
            check_sim_output=True,
        )
        if args.dump_wave:
            wave_path = DEMO_ROOT / wave_out
            if not wave_path.is_file() or wave_path.stat().st_size == 0:
                print(f"[ERROR] Expected waveform file was not generated or is empty: {wave_out}")
                sys.exit(1)
            print(f"  [WAVE] Verified waveform file: {wave_out} ({wave_path.stat().st_size:,} bytes)")
        run_cmd(
            [
                "python3",
                "scripts/compare_rtl_vs_python.py",
                f"{vdir}/golden_bpr_out.hex",
                out_bpr,
                "--width",
                "640",
                "--height",
                str(h),
                "--max-lsb",
                "0",
                "--label",
                label,
            ],
            f"3C. Python Bit-Exact Comparator (Full-Chip Demo): {label}",
        )

    # 4. Export Raw vs. Processed Visual Comparison PNGs into sim_out/
    if args.no_vis:
        print("\n>>> 4. Visual Comparison Export: skipped (--no-vis)")
    else:
        vis_jobs = [
            (
                "4A. Export Boson+ 640 Raw vs. BPR vs. Display (Ironbow 3-Panel)",
                "vectors/boson_640x512_16b/sensor_raw.hex",
                ["sim_out/top_boson_bpr.hex", "sim_out/top_boson_disp.hex"],
                ["1. BOSON+ SENSOR RAW (16B)", "2. COMPILED-CORE NUC+BPR", "3. FULL-CHIP DISPLAY OUT"],
                "ironbow",
                "sim_out/boson_raw_bpr_disp_ironbow.png",
            ),
            (
                "4B. Export Boson+ 640 Raw vs. Compiled-Core BPR (Grayscale 2-Panel)",
                "vectors/boson_640x512_16b/sensor_raw.hex",
                ["sim_out/top_boson_bpr.hex"],
                ["1. BOSON+ SENSOR RAW (16B)", "2. COMPILED-CORE NUC+BPR"],
                "gray",
                "sim_out/boson_raw_vs_bpr_gray.png",
            ),
            (
                "4C. Export ATTO640D-04+ Raw vs. BPR vs. Display (Ironbow 3-Panel)",
                "vectors/atto_640x480_14b/sensor_raw.hex",
                ["sim_out/top_atto_bpr.hex", "sim_out/top_atto_disp.hex"],
                ["1. ATTO640D SENSOR RAW (14B)", "2. COMPILED-CORE NUC+BPR", "3. FULL-CHIP DISPLAY OUT"],
                "ironbow",
                "sim_out/atto_raw_bpr_disp_ironbow.png",
            ),
            (
                "4D. Export ATTO640D-04+ Raw vs. Compiled-Core BPR (Grayscale 2-Panel)",
                "vectors/atto_640x480_14b/sensor_raw.hex",
                ["sim_out/top_atto_bpr.hex"],
                ["1. ATTO640D SENSOR RAW (14B)", "2. COMPILED-CORE NUC+BPR"],
                "gray",
                "sim_out/atto_raw_vs_bpr_gray.png",
            ),
        ]
        for title, primary, compares, labels, cmap, out_png in vis_jobs:
            run_cmd(
                [
                    "python3",
                    "scripts/view_hex_image.py",
                    primary,
                    "--compare",
                    *compares,
                    "--labels",
                    *labels,
                    "--colormap",
                    cmap,
                    "--out",
                    out_png,
                ],
                title,
            )

    if args.include_1s:
        seq1s_base = [
            "python3",
            "scripts/run_demo_1s_testcase.py",
            "--sim",
            args.sim,
            "--sensor",
            "both",
        ]
        if not args.no_vis:
            seq1s_base += ["--render-anim", "--colormap", "both"]
        if args.dump_wave:
            seq1s_base += ["--dump-wave", "--wave-format", args.wave_format]
            if args.verdi_home:
                seq1s_base += ["--verdi-home", args.verdi_home]
        run_cmd(seq1s_base, f"5A. Demo 1-Second Continuous IR RAW Sequence (BPR=ON, {args.sim})")
        run_cmd(
            seq1s_base + ["--bpr-off", "--skip-gen"],
            f"5B. Demo 1-Second Continuous IR RAW Sequence (BPR=OFF, {args.sim})",
        )

    print("\n======================================================================")
    print(f"  ALL DEMO VERIFICATION STAGES PASSED ({args.sim}, Compiled lwir_fpga_core: 0 ERRORS, 0 LSB)!")
    print("======================================================================")


if __name__ == "__main__":
    main()
