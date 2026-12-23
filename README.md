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

## What the benchmark measures

| Algorithm | Python backend | JavaScript backend | C backend |
|---|---:|---:|---:|
| Booth's algorithm | 390.92 ms | 1.74 ms | 10.62 ms |
| de Bruijn sequences (FKM) | 391.52 ms | 0.50 ms | 10.11 ms |
| Bresenham's line algorithm | 390.18 ms | 7.53 ms | 9.79 ms |

These are the whole example programs, not the algorithms in isolation:
each one generates its test data, runs the algorithm over it, and prints
a table. Every implementation is a self-contained script, timed as a
whole, with the empty-script baseline of the same language subtracted.
The C binary has no startup cost, so nothing is subtracted there.

The Python backend's ~390 ms is almost entirely the runtime's
per-operation overhead — the three algorithms differ by less than a
millisecond from each other, which is what tells you the overhead
dominates. The JavaScript backend's numbers are the algorithmic ones.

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
  the string layout, two strings were compared by pointer rather than by
  content, and the test assertions were missing from the preamble. A
  program with `@test` blocks did not compile at all.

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
