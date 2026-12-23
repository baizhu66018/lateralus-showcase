# Lateralus algorithm showcase

Three classic algorithms, ported to [Lateralus](https://github.com/bad-antics/lateralus-lang),
verified against independent reference implementations, and running
byte-identically on three backends — Python, JavaScript and C.

| | Algorithm | What it does |
|---|---|---|
| [`booth/`](booth/) | Booth's algorithm | the index of the lexicographically smallest rotation of a string |
| [`debruijn/`](debruijn/) | de Bruijn sequences (FKM) | the lexicographically smallest B(k, n) |
| [`bresenham/`](bresenham/) | Bresenham's line algorithm | integer-only line rasterisation |

Each directory holds the Lateralus port, a Python reference implementation,
the generator that produces the pinned test vectors, and the scripts that
check the two against each other.

## Why this exists

Lateralus is a young language and its examples are hard to trust at a
glance: a program that runs is not the same as a program that is right.
This repository is an attempt at the opposite — every result here is
produced by a machine, checked against something independent, and
reproducible from the sources in the tree.

Two things are worth saying about how that works.

**Every expected value is generated, never written by hand.** Each
algorithm has a generator that takes the Python reference, checks it,
and writes the pinned vectors. The test blocks in the `.ltl` files are
generated from those vectors too, so the tests and the reference cannot
drift apart. Running the generator again reproduces the committed files
byte for byte.

**Agreement between two implementations is not proof.** Two wrong
implementations can agree with each other. So the reference is also
checked against the *definition* of what it computes — for Bresenham,
that every emitted pixel is the one closest to the ideal line in its
column, and that the emitted set is exactly the set of pixels the line
passes through. That property check over 517 cases is what gives the
cross-language comparison its meaning.

## Running the verification

You need a Lateralus checkout and, for the C backend, a C compiler.

```console
$ git clone https://github.com/bad-antics/lateralus-lang
$ export LATERALUS_REPO=$PWD/lateralus-lang

$ python verify-all.py
==========================================================================
Lateralus algorithm showcase - verification across three backends
==========================================================================

lateralus: /usr/bin/python3 -m lateralus_lang (checkout: /path/to/lateralus-lang)
C compiler: /usr/bin/gcc

--------------------------------------------------------------------------
Booth's algorithm — least lexicographic rotation of a string
--------------------------------------------------------------------------
  reference self-check          : OK
  python                       : OK
  javascript                   : OK
  c                            : OK
  all backends agree            : YES
...

  Booth's algorithm                  backends: python, javascript, c
  de Bruijn sequences (FKM)          backends: python, javascript, c
  Bresenham's line algorithm         backends: python, javascript, c

==========================================================================
ALL CHECKS PASSED
==========================================================================
```

`LATERALUS_REPO` can be replaced by passing the path as the first
argument. Use `--quick` to skip the C backend, and `--json <path>` to
write the results out.

The benchmark is separate, because it measures something different:

```console
$ python bench-all.py 5
```

## Continuous integration

Every push and pull request runs the verification above on ubuntu-latest:
the C lane needs a compiler, and the runner has one. A change that makes
the three backends disagree fails the build rather than passing quietly.
The benchmark runs in the same job, and its output is attached to the
job summary.

## What the benchmark measures

| Algorithm | Python original | →Python | →JavaScript | →C |
|---|---:|---:|---:|---:|
| Booth's algorithm | 83.22 ms | 569.21 ms | 200.43 ms | **24.48 ms** |
| de Bruijn sequences (FKM) | 69.07 ms | 538.58 ms | 227.68 ms | **28.10 ms** |
| Bresenham's line algorithm | 40.77 ms | 445.30 ms | 134.24 ms | **11.71 ms** |

The **Python original** is the reference implementation with a `main`
that prints exactly what the port prints, so the two can be compared
byte for byte. It is the same algorithm; only the entry point differs.
In every case the compiled C backend is faster than the original:
2.4x for Booth, 2.4x for de Bruijn, 3.5x for Bresenham.

**Method.** Median of 9 runs after 2 warmups. The output goes to a file
rather than a pipe — a pipe makes every implementation I/O-bound and
hides the difference between them. Compilation is excluded; process
startup and output are included. Line endings are normalised before the
outputs are compared, because the Python backend emits CRLF on Windows
and the others emit LF. Host: Windows 11, gcc 16.2.0, Node 24.21.0,
CPython 3.12.14.

The Python backend's ~500 ms is almost entirely the runtime's
per-operation overhead: the three algorithms differ by less than a
hundred milliseconds from each other, which is what tells you the
overhead dominates. The C backend's numbers are the algorithmic ones.

## The two backend fixes this depends on

Running on all three backends needs two fixes upstream, because the
examples exercise exactly the parts of each backend that were broken:

- **[#2769](https://github.com/bad-antics/lateralus-lang/pull/2769)** —
  on the JavaScript backend `xs + [y]` was emitted as JavaScript's `+`,
  which concatenates arrays into a string. A list of pixels could not be
  built there at all.
- **[#2770](https://github.com/bad-antics/lateralus-lang/pull/2770)** —
  on the C backend `str(x)` was emitted inside a bare `println(...)`,
  `len(x)` did not exist, `s[i]` indexed into the list layout instead of
  the string layout, a boxed list element was not unwrapped when it met
  a concrete value, and the test assertions were missing from the
  preamble. A program with `@test` blocks did not compile at all.

  One of those fixes changes the answer rather than just the
  compilation. Two strings were compared by pointer, and `s[i]` is a
  one-character string that is a fresh object every time it is read, so
  `s[i] == s[j]` was false even for equal characters. Booth's algorithm
  compares characters of a doubled string, so it took the wrong branch
  every time and returned a rotation that was not the least one — for
  "banana" it returned "banana" at index 2 instead of "abanan" at index
  5.

The examples themselves are upstream as well:
[Booth #2703](https://github.com/bad-antics/lateralus-lang/pull/2703),
[de Bruijn #2709](https://github.com/bad-antics/lateralus-lang/pull/2709),
[Bresenham #2772](https://github.com/bad-antics/lateralus-lang/pull/2772).

## Layout

```
verify-all.py            one entry point: every algorithm, every backend
bench-all.py             the benchmark above
bench-results.json       its output

booth/
  booth_rotation.ltl     the Lateralus port
  README.md              method, verification, measurements
  bench.py               the benchmark for this algorithm
  crosscheck.py          reference vs. the port, case by case
  vectors.txt            the pinned vectors (generated)
  reference/
    booth.py             the reference implementation
    gen_vectors.py       produces vectors.txt
    gen_ltl_tests.py     expands vectors.txt into the @test blocks

debruijn/                the same shape
bresenham/
```

The `reference/` directory of each algorithm is the source of truth for
that algorithm's expected values. Everything else can be regenerated
from it.

## Notes for anyone porting to a new backend

Three things about Lateralus are worth knowing before starting, because
they shape how a portable example has to be written:

- **There is no usable list append.** `x = x + [y]` rebinds the local
  name on the Python backend, and it was string concatenation on the
  JavaScript backend. Portables accumulate into a string instead.
- **`/` is floating-point division.** `8 / 2` is `4.0`, not `4`. A
  repeated-halving loop written as `e = e / 2` never reaches zero.
- **The string representation matters for performance.** `ltl_str_concat`
  allocates and copies, so building a string one character at a time is
  quadratic. A version that accumulated into a list and joined once would
  show the C backend's real speed — but the list handling is not
  portable across the backends yet, which is why these examples do it
  the slow way.

Each algorithm's README has the details for that algorithm.

## License

MIT, matching the upstream project.
