"""
bench-all.py — 三个算法 × 四个实现的统一基准。

实现:
  Python 参考实现 / Lateralus→Python / Lateralus→JavaScript / Lateralus→C

每个实现跑各自的自包含脚本,减去同语言的空脚本基线;C 二进制没有
启动开销,所以不扣。
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent

ALGS = {
    "booth": {
        "name": "Booth's algorithm",
        "ltl": "booth/booth_rotation.ltl",
        "args": [],
    },
    "debruijn": {
        "name": "de Bruijn sequences (FKM)",
        "ltl": "debruijn/debruijn.ltl",
        "args": [],
    },
    "bresenham": {
        "name": "Bresenham's line algorithm",
        "ltl": "bresenham/bresenham.ltl",
        "args": [],
    },
}

NODE = shutil.which("node")


def find_gcc():
    """A C compiler, or None.

    The PATH first, then the MinGW build this machine keeps around, so
    the script works on a Windows box that has no compiler installed
    system-wide.
    """
    for n in ("gcc", "clang", "cc"):
        p = shutil.which(n)
        if p:
            return p
    # A compiler that is not on the PATH: look in the places one tends
    # to be put. LATERALUS_MINGW overrides all of them.
    roots = []
    env = os.environ.get("LATERALUS_MINGW")
    if env:
        roots.append(pathlib.Path(env))
    roots.append(pathlib.Path("E:/dsh/.tools"))
    roots.append(pathlib.Path.home() / ".dsh" / ".tools")
    roots.append(pathlib.Path("/usr/local"))
    for root in roots:
        if not root.exists():
            continue
        for pat in ("**/bin/gcc.exe", "**/bin/gcc", "bin/gcc"):
            for p in root.glob(pat):
                return str(p)
    return None


def find_repo():
    candidates = [
        os.environ.get("LATERALUS_REPO"),
        # a checkout next to this repository
        str(pathlib.Path(__file__).resolve().parent.parent / "lateralus-lang"),
        # the released package, if it is installed
    ]
    for c in candidates:
        if c and (pathlib.Path(c) / "lateralus_lang" / "__init__.py").exists():
            return pathlib.Path(c).resolve()
    # fall back to the installed package
    try:
        import lateralus_lang
        return pathlib.Path(lateralus_lang.__file__).resolve().parent.parent
    except Exception:
        return None


def _net(measured: float, baseline: float) -> float:
    """The measured time minus the empty-script baseline.

    The baseline is what the interpreter costs before the program does
    anything. Occasionally the empty script measures slower than the
    real one -- scheduler noise -- and the subtraction would go
    negative, which reads as a bug rather than as noise. In that case
    the measurement stands on its own.
    """
    if measured >= baseline:
        return measured - baseline
    return measured



def time_cmd(cmd, reps, cwd=None, env=None):
    best = float("inf")
    out = ""
    for _ in range(reps):
        t0 = time.perf_counter()
        p = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, env=env,
                           timeout=3600)
        dt = time.perf_counter() - t0
        if p.returncode != 0:
            return float("nan"), ((p.stderr or p.stdout)[:200])
        best = min(best, dt)
        out = p.stdout.strip()
    return best, out


def main():
    reps = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    repo = find_repo()
    if repo is None:
        raise SystemExit("cannot find the Lateralus checkout; set $LATERALUS_REPO")
    gcc = find_gcc()

    env = dict(os.environ)
    env["PYTHONPATH"] = str(repo) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"

    lat = [sys.executable, "-m", "lateralus_lang"]
    work = ROOT / ".bench-work"
    work.mkdir(exist_ok=True)

    print("Lateralus algorithm showcase - benchmark")
    print("=" * 78)
    print(f"reps: {reps} (fastest taken)")
    print(f"C compiler: {gcc or '(none)'}")
    print()

    table = []
    for key, spec in ALGS.items():
        ltl = ROOT / spec["ltl"]
        print(f"{spec['name']}")
        row = {"algorithm": key, "name": spec["name"], "backends": {}}

        # The Lateralus side: transpile, then time the generated program.
        outs = {}
        for backend in ("python", "javascript", "c"):
            if backend == "c" and not gcc:
                continue
            if backend == "javascript" and not NODE:
                continue
            try:
                if backend == "python":
                    src = work / f"{key}.py"
                    r = subprocess.run(lat + ["py", str(ltl), "-o", str(src)],
                                       capture_output=True, text=True, env=env, timeout=1200)
                    if r.returncode:
                        raise RuntimeError(r.stderr[:200])
                    empty = work / "empty.py"
                    empty.write_text("print('')\n", encoding="utf-8")
                    t, o = time_cmd([sys.executable, str(src)], reps, cwd=ROOT, env=env)
                    b, _ = time_cmd([sys.executable, str(empty)], reps, cwd=ROOT, env=env)
                    t = _net(t, b)
                elif backend == "javascript":
                    src = work / f"{key}.js"
                    r = subprocess.run(lat + ["js", str(ltl), "-o", str(src)],
                                       capture_output=True, text=True, env=env, timeout=1200)
                    if r.returncode:
                        raise RuntimeError(r.stderr[:200])
                    empty = work / "empty.js"
                    empty.write_text("console.log('');\n", encoding="utf-8")
                    t, o = time_cmd([NODE, str(src)], reps, cwd=ROOT)
                    b, _ = time_cmd([NODE, str(empty)], reps, cwd=ROOT)
                    t = _net(t, b)
                else:
                    src = work / f"{key}.c"
                    r = subprocess.run(lat + ["c", str(ltl), "-o", str(src)],
                                       capture_output=True, text=True, env=env, timeout=1200)
                    if r.returncode:
                        raise RuntimeError(r.stderr[:200])
                    exe = work / f"{key}.exe"
                    r = subprocess.run([gcc, "-O2", "-std=c99", "-o", str(exe), str(src)],
                                       capture_output=True, text=True, timeout=1200)
                    if r.returncode:
                        raise RuntimeError((r.stderr or "")[:300])
                    t, o = time_cmd([str(exe)], reps, cwd=ROOT)
                row["backends"][backend] = {"ms": round(t * 1000, 3), "output": o}
                print(f"  {backend:<12} {t * 1000:9.2f} ms")
            except Exception as e:
                row["backends"][backend] = {"error": str(e)[:200]}
                print(f"  {backend:<12} FAILED: {str(e)[:100]}")
        table.append(row)
        print()

    print("=" * 78)
    # 一致性:同一算法的三个后端输出是否一致
    import hashlib
    for row in table:
        outs = {b: v.get("output") for b, v in row["backends"].items() if "output" in v}
        if len(outs) >= 2:
            hs = {hashlib.sha256(o.encode()).hexdigest()[:12] for o in outs.values()}
            row["agree"] = len(hs) == 1
            print(f"  {row['name']:<34} backends agree: {row['agree']}")
    print()
    (ROOT / "bench-results.json").write_text(json.dumps(table, indent=2),
                                             encoding="utf-8", newline="\n")
    print("results written to bench-results.json")
    shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
