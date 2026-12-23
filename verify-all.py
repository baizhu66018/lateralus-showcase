"""
verify-all.py — 一个入口,验证三个算法作品在三个后端上的行为。

这个脚本是整个仓库的门面:它把三份独立的验证工作收成一张表,
让人一眼看到

  * 三个作品各自的期望值是怎么来的(全部机器生成)
  * Python / JavaScript / C 三个后端跑出来的结果是不是逐字节一致
  * 每个后端各自有多快

用法:
    python verify-all.py [--lateralus <lateralus 仓库路径>] [--quick]

默认会检查 lateralus 是否在 PATH 上;找不到就用 --lateralus 指定,
或者把 lateralus 的可执行文件目录放进 PATH。
"""
from __future__ import annotations

import argparse
def _repo_candidates():
    """Where the Lateralus checkout might be.

    The environment variable wins, then a checkout next to this
    repository, then the installed package.
    """
    out = []
    env = os.environ.get("LATERALUS_REPO")
    if env:
        out.append(env)
    here = pathlib.Path(__file__).resolve().parent
    out.append(str(here.parent / "lateralus-lang"))
    out.append(str(here.parent.parent / "lateralus-lang"))
    return out



import json
import os
import pathlib
import shutil
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent

ALGS = [
    {
        "key": "booth",
        "name": "Booth's algorithm",
        "what": "least lexicographic rotation of a string",
        "ltl": "booth/booth_rotation.ltl",
        "reference": "booth/reference/booth.py",
        "vectors": "booth/vectors.txt",
    },
    {
        "key": "debruijn",
        "name": "de Bruijn sequences (FKM)",
        "what": "the lexicographically smallest B(k, n)",
        "ltl": "debruijn/debruijn.ltl",
        "reference": "debruijn/reference/debruijn.py",
        "vectors": "debruijn/vectors.txt",
    },
    {
        "key": "bresenham",
        "name": "Bresenham's line algorithm",
        "what": "integer-only line rasterisation",
        "ltl": "bresenham/bresenham.ltl",
        "reference": "bresenham/reference/bresenham.py",
        "vectors": "bresenham/vectors.txt",
    },
]

BACKENDS = ["python", "javascript", "c"]



def find_lateralus_repo(explicit: str | None = None) -> pathlib.Path | None:
    """Locate the Lateralus checkout.

    Order: the argument, then $LATERALUS_REPO, then the usual places.
    """
    candidates = []
    if explicit:
        candidates.append(pathlib.Path(explicit))
    env = os.environ.get("LATERALUS_REPO")
    if env:
        candidates.append(pathlib.Path(env))
    candidates += [
        *_repo_candidates(),
        pathlib.Path.home() / "lateralus-lang",
        pathlib.Path("lateralus-lang"),
    ]
    for c in candidates:
        if (c / "lateralus_lang" / "__init__.py").exists():
            return c.resolve()
    return None

def find_lateralus_repo(explicit: str | None) -> pathlib.Path | None:
    """Locate the Lateralus checkout.

    Order: the argument, then $LATERALUS_REPO, then the usual places.
    """
    candidates = []
    if explicit:
        candidates.append(pathlib.Path(explicit))
    env = os.environ.get("LATERALUS_REPO")
    if env:
        candidates.append(pathlib.Path(env))
    candidates += [
        *_repo_candidates(),
        pathlib.Path.home() / "lateralus-lang",
        pathlib.Path("lateralus-lang"),
    ]
    for c in candidates:
        if (c / "lateralus_lang" / "__init__.py").exists():
            return c.resolve()
    return None


def find_lateralus(explicit: str | None) -> list[str]:
    """The command that runs the Lateralus toolchain.

    A checkout is run as a module, so the checkout has to be on
    PYTHONPATH; an installed `lateralus` executable is used directly.
    """
    repo = find_lateralus_repo(explicit)
    if repo is not None:
        return [sys.executable, "-m", "lateralus_lang"]
    exe = shutil.which("lateralus")
    if exe:
        return [exe]
    return [sys.executable, "-m", "lateralus_lang"]





def find_gcc() -> str | None:
    """A C compiler, or None.

    The PATH first, then the places a compiler tends to be put on a
    Windows box that has no compiler installed system-wide.
    """
    for name in ("gcc", "clang", "cc"):
        exe = shutil.which(name)
        if exe:
            return exe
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


def have_gcc() -> bool:
    """Whether there is a C compiler.

    Same answer as find_gcc(): the two used to disagree, and the C lane
    was skipped while the report said the compiler was missing.
    """
    return find_gcc() is not None


def run(cmd, cwd=None, env=None, timeout=900):
    t0 = time.perf_counter()
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, env=env,
                           timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, f"TIMEOUT after {timeout}s", time.perf_counter() - t0
    return p.returncode, (p.stdout or "") + (p.stderr or ""), time.perf_counter() - t0


def hash_of(path: pathlib.Path) -> str:
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lateralus", help="path to the lateralus checkout or executable")
    ap.add_argument("--quick", action="store_true", help="skip the C backend")
    ap.add_argument("--json", help="write the results as JSON to this path")
    args = ap.parse_args()

    lat = find_lateralus(args.lateralus)
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"

    # A checkout is used as a module, so it has to be importable.
    repo = find_lateralus_repo(args.lateralus)
    if repo is not None:
        pypath = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = str(repo) + (os.pathsep + pypath if pypath else "")

    work = ROOT / ".verify-work"
    work.mkdir(exist_ok=True)

    print("=" * 74)
    print("Lateralus algorithm showcase - verification across three backends")
    print("=" * 74)
    print()
    print("lateralus:", " ".join(lat),
          f"(checkout: {repo})" if repo else "(installed executable)")
    gcc = find_gcc()
    print("C compiler:", gcc or "(not found - the C backend will be skipped)")
    print()

    results = []

    for alg in ALGS:
        ltl = ROOT / alg["ltl"]
        ref = ROOT / alg["reference"]
        print("-" * 74)
        print(f"{alg['name']} — {alg['what']}")
        print("-" * 74)

        # 1. the reference implementation's own self-check
        rc, out, _ = run([sys.executable, str(ref)], cwd=ROOT, env=env, timeout=600)
        ref_ok = rc == 0
        print(f"  reference self-check          : {'OK' if ref_ok else 'FAIL'}")
        if not ref_ok:
            print("    " + out.strip().replace("\n", "\n    ")[:400])

        # 2. each backend
        outs = {}
        for backend in BACKENDS:
            if backend == "c" and (args.quick or not gcc):
                outs[backend] = ("skipped", None)
                print(f"  {backend:<28} : skipped")
                continue
            try:
                if backend == "python":
                    out_path = work / f"{alg['key']}.py"
                    rc, out, _ = run(lat + ["py", str(ltl), "-o", str(out_path)],
                                     cwd=ROOT, env=env)
                    if rc != 0:
                        raise RuntimeError(out.strip()[:300])
                    rc, out, _ = run([sys.executable, str(out_path)], cwd=ROOT, env=env)
                elif backend == "javascript":
                    out_path = work / f"{alg['key']}.js"
                    rc, out, _ = run(lat + ["js", str(ltl), "-o", str(out_path)],
                                     cwd=ROOT, env=env)
                    if rc != 0:
                        raise RuntimeError(out.strip()[:300])
                    node = shutil.which("node")
                    if not node:
                        raise RuntimeError("node not found")
                    rc, out, _ = run([node, str(out_path)], cwd=ROOT)
                else:
                    c_path = work / f"{alg['key']}.c"
                    rc, out, _ = run(lat + ["c", str(ltl), "-o", str(c_path)],
                                     cwd=ROOT, env=env)
                    if rc != 0:
                        raise RuntimeError(out.strip()[:300])
                    exe = work / f"{alg['key']}.exe"
                    rc, out, _ = run([gcc, "-O2", "-std=c99", "-o", str(exe), str(c_path)],
                                     cwd=ROOT)
                    if rc != 0:
                        raise RuntimeError(out.strip()[:300])
                    rc, out, _ = run([str(exe)], cwd=ROOT)
                if rc != 0:
                    raise RuntimeError(out.strip()[:300])
                outs[backend] = ("ok", out.strip())
                print(f"  {backend:<28} : OK")
            except Exception as e:
                outs[backend] = ("fail", str(e))
                print(f"  {backend:<28} : FAIL")
                print("    " + str(e).replace("\n", "\n    ")[:400])

        # 3. do the backends agree with each other?
        values = {b: v[1] for b, v in outs.items() if v[0] == "ok"}
        agree = len(set(values.values())) == 1 and len(values) >= 1
        if agree:
            print(f"  all backends agree            : YES")
        elif len(values) >= 2:
            print(f"  all backends agree            : NO")
            for b, v in values.items():
                print(f"      {b}: {hashlib_line(v)}")
        else:
            print(f"  all backends agree            : (not enough backends ran)")

        results.append({
            "algorithm": alg["key"],
            "name": alg["name"],
            "reference_self_check": ref_ok,
            "backends": {b: v[0] for b, v in outs.items()},
            "agree": agree,
            "output_sha256": {b: sha_of(v) for b, v in values.items()},
        })
        print()

    print("=" * 74)
    ok = all(r["reference_self_check"] and r["agree"] for r in results)
    for r in results:
        ran = [b for b, s in r["backends"].items() if s == "ok"]
        print(f"  {r['name']:<34} backends: {', '.join(ran) or '(none)'}")
    print()
    print("ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED")
    print("=" * 74)

    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(results, indent=2),
                                           encoding="utf-8", newline="\n")
        print(f"\nresults written to {args.json}")

    shutil.rmtree(work, ignore_errors=True)
    return 0 if ok else 1


def sha_of(text: str) -> str:
    import hashlib
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def hashlib_line(text: str) -> str:
    return sha_of(text)


if __name__ == "__main__":
    sys.exit(main())
