---
title: "Python 3.15 for Data and Platform Engineers: Free Threading, abi3t, the JIT and Lazy Imports"
layout: post
date: 2026-12-11
description: "What Python 3.15 changes for data pipelines and platforms: abi3t, JIT gains, lazy imports, UTF-8 by default, frozendict, the removals that break code, and how to plan the upgrade."
image: "pton.jpg"
cover: "covers/python-3-15-data-engineers.svg"
categories: ["Computer Science", "Data Engineering"]
---

Python 3.15.0 was released on 9 October 2026, and the documentation is already at 3.15.3. For people who run Python in production (ETL jobs, Airflow or Dagster workers, notebooks backed by shared images, internal CLIs, services that wrap native libraries) a new minor version is less about syntax and more about three questions: what gets faster, what breaks, and when the native dependencies are ready.

This post goes through the changes in 3.15 that matter most from that angle: the state of the free-threaded (no-GIL) build and its new stable ABI, `abi3t`; the experimental JIT and the figures the CPython team publishes for it; explicit lazy imports; UTF-8 as the default text encoding; a few smaller additions such as `frozendict`, `sentinel` and unpacking in comprehensions; and the removals that can break existing code. It ends with an upgrade checklist, including which data libraries ship free-threaded wheels for 3.15 today.

All sources are public and linked at the end: mostly the official "What's New in Python 3.15" page, the PEPs and the python.org release page. The wheel availability comes from the PyPI JSON API, queried on 11 December 2026. I did not benchmark anything, and the code examples are illustrative, copied or adapted from the official documentation, not run on a live system.

## 1. Release facts

| Item | Value | Source |
|---|---|---|
| 3.15.0 release date | 9 October 2026 | python.org release page |
| Latest patch release at time of writing | 3.15.3 | docs.python.org |
| Free-threaded build | Officially supported but optional since 3.14 (PEP 779) | PEP 779, What's New 3.14 |
| JIT compiler | Still labelled experimental, off unless built in | What's New 3.15, configure docs |

The patch notes matter too: 3.15.2 fixed a 3.15.0 regression where threads doing first-time `import package.submodule` imports concurrently could deadlock or hit spurious import errors.

## 2. Free threading and the new `abi3t` stable ABI

### 2.1 Where the free-threaded build stands

The free-threaded build of CPython runs without the global interpreter lock (GIL), so threads executing Python code can use several cores at once. It first shipped in 3.13 as experimental. PEP 779 defined the criteria for "phase II", in which the build becomes "officially supported but still optional", and 3.14 entered that phase. Phase III, making it the default build, is explicitly left to a future PEP. Nothing in the 3.15 release notes changes that status: in 3.15 you still opt into the free-threaded interpreter, usually called `python3.15t`.

The cost on single-threaded code is the main trade-off. The 3.15 free-threading HOWTO states: "On the pyperformance benchmark suite, the average overhead ranges from about 1% on macOS aarch64 to 8% on x86-64 Linux systems." It also lists known limitations that matter for data code, for example that sharing one iterator object between threads is generally not thread-safe, and that memory use is higher.

In 3.15 the official macOS installers install free-threading support by default, and `mimalloc` became the default raw-memory allocator, which the release notes say helps free-threaded builds.

To check what you are running, the HOWTO recommends `sysconfig` for the build and `sys._is_gil_enabled()` for the running process. The second matters because a free-threaded interpreter re-enables the GIL, with a warning, when it imports a C extension that does not declare support for free threading.

```python
import sys, sysconfig

print(sysconfig.get_config_var("Py_GIL_DISABLED") == 1)  # build supports free threading
print(sys._is_gil_enabled())                              # is the GIL active right now?
```

### 2.2 Why `abi3t` matters

Most of the data stack is native code: NumPy, pandas, PyArrow, SciPy, database drivers, Rust-based tools. A C extension normally has to be compiled once per Python minor version (`cp314`, `cp315`...). The **stable ABI**, tagged `abi3`, avoids that: an extension built against it keeps working on later versions, so a single wheel covers 3.11, 3.12, 3.13 and so on. Many Rust extensions built with PyO3 and Maturin ship this way.

Until now, free-threaded builds had no stable ABI. PEP 803 puts it bluntly: "The Stable ABI is currently not available for free-threaded builds." Every free-threaded wheel therefore had to be built per version (`cp313t`, `cp314t`, `cp315t`), which multiplies the build matrix and delays support for each new release.

PEP 803 (status Final, Python 3.15) adds a second stable ABI, **`abi3t`**, for free-threaded builds. Its main points:

- `abi3t` makes the `PyObject` structure opaque. Extensions can no longer read its fields directly, use `sizeof(PyObject)` or embed it in their own structs. They must use accessor functions such as `Py_TYPE(o)` and store instance data through `PyObject_GetTypeData()` (PEP 697).
- Modules must be exported with the new `PyModExport_*` hook (PEP 793) and the `PySlot` structure (PEP 820) instead of the classic `PyInit_*` function with a static `PyModuleDef`.
- The recommended wheel tag is the compressed `cp315-abi3.abi3t`, which the PEP describes as compatible with both GIL-enabled and free-threaded builds of 3.15 and later. A `cp315-abi3t`-only tag is possible but discouraged.
- The minimum is 3.15: the headers refuse to compile for `abi3t` against 3.14 or earlier.
- On the other side, PEP 803 states that in 3.15, "Free-threaded builds will [...] *not* load extensions with the `abi3` tag."

The release notes list meson-python, scikit-build-core and Maturin as build tools with `abi3t` support. `abi3t` is an ABI, not a thread-safety guarantee: an extension still has to protect its own shared state (3.15 adds `PyCriticalSection` APIs for that, according to PEP 803).

The effect is not immediate: projects need source changes first, and the release notes advise those that cannot move to keep building `abi3` and `cp315t` separately. Over time it should shorten the wait for free-threaded wheels of smaller native packages.

## 3. The experimental JIT: what the figures say

CPython has shipped an optional just-in-time compiler since 3.13. In 3.15 it is still experimental, and it is only present if CPython was built with `--enable-experimental-jit`. The configure documentation describes the modes: `yes` builds and enables it (disable at runtime with `PYTHON_JIT=0`), `yes-off` builds it but leaves it off (enable with `PYTHON_JIT=1`), and `no` is the default.

The 3.15 release notes describe a substantial rework: a new tracing frontend that "records actual execution paths through code, rather than estimating them", basic register allocation, reference-count elision and other optimizations. LLVM 21 is needed at build time only.

The CPython team reports these pyperformance results:

| Platform | Baseline | Reported JIT gain (geometric mean) |
|---|---|---|
| x86-64 Linux | Standard interpreter, all optimizations | 7-8% |
| AArch64 macOS | Tail-calling interpreter, all optimizations | 11-12% |

The same paragraph adds that, per benchmark, results "range from roughly 15% slowdown to over 100% speedup". That spread is the important part for platform teams. A geometric mean over a benchmark suite does not predict a given workload, and pure Python loops benefit more than code that spends its time inside NumPy, Arrow or a database driver, where the JIT has nothing to compile. If you build your own interpreter images, the `yes-off` mode is a reasonable way to ship the JIT and turn it on per job with an environment variable after measuring.

Two related changes need no opt-in: the official Windows 64-bit binaries now use the tail-calling interpreter, and CPython is built with frame pointers by default (PEP 831), which gives system profilers such as `perf` usable native stacks. Extensions with custom build systems should add `-fno-omit-frame-pointer` to keep the unwind chain intact.

## 4. Explicit lazy imports (PEP 810)

PEP 810 (Final, Python 3.15) adds a `lazy` soft keyword. A lazy import binds a proxy object; the module is actually loaded the first time the name is used. The example below is the one from the release notes:

```python
lazy import json
lazy from pathlib import Path

print("Starting up...")  # json and pathlib are not loaded yet

data = json.loads('{"key": "value"}')  # json is loaded here
p = Path(".")                          # pathlib is loaded here
```

The rules worth knowing before adopting it:

- `lazy` is only allowed at module level. Using it inside a function, a class, or a `try`/`except`/`finally` block is a `SyntaxError`, as are `lazy from x import *` and `lazy from __future__ import ...`.
- Import errors move from import time to first use. The traceback shows both the access site and the original import statement.
- A lazily imported module does not appear in `sys.modules` until it is first used; its name is recorded in `sys.lazy_modules`.
- Resolution follows the normal import lock: according to the PEP, exactly one thread performs the import and rebinds the global, and no special handling is needed for free threading.
- For code that must also run on older versions, a module can declare `__lazy_modules__ = ["json", "pathlib"]` to make ordinary `import` statements for those names lazy on 3.15.

The PEP says startup time reductions of 50-70% are seen "in practice" and memory savings of 30-40% "in real workloads", without naming the measured systems; the one attributed figure is a 10-20% faster startup for PySide applications. Treat these as indications. Good targets are CLIs and short-lived jobs that import heavy libraries (pandas, cloud SDKs) for paths most runs never reach; the risk is import-time side effects, such as plugin registration, that silently stop happening at startup.

## 5. UTF-8 by default (PEP 686)

In 3.15, Python's UTF-8 Mode is on by default. The release notes summarise it as: "Python now uses UTF-8 as the default encoding, independent of the system's environment." This applies when no `encoding` argument is given, so `open("data.csv")` now reads UTF-8 everywhere. PEP 686 notes that the change "mostly affects Windows users", since most Unix systems already use a UTF-8 locale.

Where this bites in data work:

- Files written by older tools in a legacy code page (cp1252 exports from desktop software, for example) and read without an explicit encoding will now be decoded as UTF-8, which can raise `UnicodeDecodeError` or, worse, change behaviour silently only on some machines.
- `subprocess` with `text=True` follows the same default. PEP 686 suggests replacing `text=True` with an explicit `encoding="utf-8"` or `encoding="locale"`.

The opt-out is `PYTHONUTF8=0` or `-X utf8=0`. To find the code that relies on the default, run your test suite on 3.14 or 3.15 with `-X warn_default_encoding` or `PYTHONWARNDEFAULTENCODING`, which emit an `EncodingWarning` wherever the default encoding is used, then pass `encoding=` explicitly.

## 6. Smaller additions worth knowing

All of these are listed in the 3.15 release notes and on the python.org release page, and their PEPs are marked Final for Python 3.15.

- **`frozendict` (PEP 814).** An immutable, hashable mapping (hashable when its keys and values are). It preserves insertion order, but equality ignores order. It is *not* a `dict` subclass, so code that checks `isinstance(x, dict)` will reject it; `collections.abc.Mapping` is the safer check. `json` gained an `array_hook` parameter, so `object_pairs_hook=frozendict` with `array_hook=tuple` gives a fully immutable parsed document, convenient for configuration objects shared across threads.
- **`sentinel` (PEP 661).** A built-in type for unique marker values ("no value passed" defaults) with a readable repr, identity preserved on copy, support for `|` in type expressions, and pickling when importable by module and name.
- **Unpacking in comprehensions (PEP 798).** `[*L for L in lists]` flattens one level, and `{**d for d in dicts}` merges dictionaries, later keys winning. It also works in set, generator and async generator expressions.
- **Profiling (PEP 799).** A new `profiling` package groups `profiling.tracing` (the former `cProfile`, which remains as an alias) and `profiling.sampling`, the new Tachyon sampling profiler. Tachyon attaches to a running process without code changes, samples at up to 1,000,000 Hz according to the release notes, and has `wall`, `cpu`, `gil` and `exception` modes with flame graph and other outputs. The `gil` mode is directly useful for deciding whether a threaded workload would gain anything from the free-threaded build.
- **Startup configuration files (PEP 829).** It starts a deprecation path for `import` lines in `.pth` files: silently ignored from 3.18, with `.pth` files required to be `utf-8-sig` encoded by 3.20. Tools that rely on `.pth` import hooks (some coverage and instrumentation setups) should watch this.

```python
lists = [[1, 2], [3, 4], [5]]
flat = [*L for L in lists]          # [1, 2, 3, 4, 5]

dicts = [{"a": 1}, {"b": 2}, {"a": 3}]
merged = {**d for d in dicts}       # {'a': 3, 'b': 2}
```

## 7. Changes that can break existing code

The "Removed" and "Porting to Python 3.15" sections are long; these are the items most likely to affect data and platform code.

| Change | Likely impact |
|---|---|
| UTF-8 default encoding (PEP 686) | Reading legacy-encoded files without `encoding=` |
| All `sqlite3.connect()` parameters except *database* are keyword-only | `sqlite3.connect(path, 5.0)`-style calls fail |
| `importlib.metadata` raises `MetadataNotFound` instead of returning empty metadata | Plugin loaders and version checks |
| `datetime.strptime()` with `%d` and no year raises `ValueError` | Log and file-name parsing |
| `argparse` infers *dest* from a single-dash long option (`-f`, `-foo` gives `foo`) | Internal CLIs |
| `base64.urlsafe_b64decode()` no longer requires padding | Validation code that relied on the error |
| `assertWarns()` no longer swallows non-matching warnings | Test suites with strict warning filters |
| Free-threaded builds no longer load `abi3` extensions (PEP 803) | Packages without `cp315t` or `abi3t` wheels |
| Removed: `sre_compile`, `sre_parse`, `sre_constants`, `glob.glob0/glob1`, `importlib.abc.Loader.load_module()`, `pathlib.PurePath.is_reserved()`, `typing.no_type_check_decorator`, keyword syntax for `NamedTuple` | Old code and vendored libraries |
| C API removals such as `PyWeakref_GetObject()` and the `Py_GetPath()` family | Older native extensions fail to build |

Also note that the incremental garbage collector introduced in 3.14.0 was reverted to the generational collector in 3.14.5 and is not in 3.15, so memory-profile comparisons against early 3.14 releases may differ for that reason. The `profile` module is deprecated and scheduled for removal in 3.17.

## 8. Planning the upgrade

### 8.1 Native wheels on 3.15

On 11 December 2026, the PyPI JSON API lists these wheels for the latest releases:

| Package (version) | `cp315` wheels | `cp315t` (free-threaded) wheels |
|---|---|---|
| numpy 2.5.5 | yes | yes: Linux (glibc and musl), macOS, Windows |
| pandas 3.1.2 | yes | yes: Linux (glibc and musl), macOS, Windows |
| pyarrow 26.0.1 | yes | yes: Linux (glibc and musl), macOS, Windows x64 |
| scipy 1.18.1 | yes | yes |
| polars 2.2.0 | via `polars-runtime-64`, tagged `cp311-abi3` | none tagged `cp315t` or `abi3t` |

Polars ships only `abi3` runtime wheels, which cover the regular 3.15 interpreter. Since PEP 803 says 3.15 free-threaded builds do not load `abi3` extensions, I found no wheel a `python3.15t` would pick (untested; check before relying on it). More generally, the [free-threading compatibility tracker](https://py-free-threading.github.io/tracking/) records when each project first supported free threading; a wheel that installs is not the same as a library that is thread-safe under concurrent use.

### 8.2 Checklist

1. **Wait for the patch releases you need.** 3.15.2 fixes a concurrent-import deadlock introduced in 3.15.0; start from 3.15.2 or later.
2. **Run tests on 3.14 with `-X warn_default_encoding`** and add explicit `encoding=` arguments before switching. This is the change most likely to break things silently.
3. **Resolve your lockfile against 3.15** and list every dependency that falls back to an sdist. These are your blockers, especially in slim container images without compilers.
4. **Grep for the removals** in section 7, including vendored code and old internal libraries.
5. **Treat the JIT as an experiment.** Build with `--enable-experimental-jit=yes-off`, enable it per workload with `PYTHON_JIT=1`, and keep it only where your own measurements show a gain.
6. **Treat free threading as a separate project.** Profile first (Tachyon's `gil` mode helps): it targets CPU-bound pure Python in threads, not code that already releases the GIL inside NumPy or Arrow. After imports, check `sys._is_gil_enabled()`.
7. **Adopt lazy imports where startup matters**, CLIs and short jobs first, and test import-time side effects.
8. **If you maintain a native extension**, plan the `abi3t` migration and keep building `cp315t` until it is done.

### 8.3 When not to move yet

If your platform depends on a native package without 3.15 wheels, or on a cloud runtime that does not yet offer 3.15, there is little urgency: 3.14 is still maintained, and the gains in 3.15 are incremental for most data workloads. Open questions remain: how fast the ecosystem adopts `abi3t`, whether the JIT leaves experimental status in 3.16, and when a phase III PEP for free threading appears. None of these had an answer in the official sources as of December 2026.

## Sources

- Python Software Foundation. [What's New in Python 3.15](https://docs.python.org/3.15/whatsnew/3.15.html).
- Python Software Foundation. [Python 3.15.0 release page](https://www.python.org/downloads/release/python-3150/).
- Python Software Foundation. [Python support for free threading (HOWTO, 3.15)](https://docs.python.org/3.15/howto/free-threading-python.html).
- Python Software Foundation. [Configure Python: --enable-experimental-jit, --disable-gil](https://docs.python.org/3.15/using/configure.html).
- Python Software Foundation. [io module: text encoding and opt-in EncodingWarning](https://docs.python.org/3.15/library/io.html).
- Python Software Foundation. [What's New in Python 3.14](https://docs.python.org/3.14/whatsnew/3.14.html).
- [PEP 779: Criteria for supported status for free-threaded Python](https://peps.python.org/pep-0779/).
- [PEP 803: "abi3t": Stable ABI for Free-Threaded Builds](https://peps.python.org/pep-0803/).
- [PEP 810: Explicit lazy imports](https://peps.python.org/pep-0810/).
- [PEP 686: Make UTF-8 mode default](https://peps.python.org/pep-0686/).
- [PEP 814: Add frozendict built-in type](https://peps.python.org/pep-0814/).
- [PEP 661: Sentinel Values](https://peps.python.org/pep-0661/).
- [PEP 798: Unpacking in Comprehensions](https://peps.python.org/pep-0798/).
- [PEP 799: A dedicated profiling package for organizing Python profiling tools](https://peps.python.org/pep-0799/).
- [PEP 831: Frame Pointers Everywhere: Enabling System-Level Observability for Python](https://peps.python.org/pep-0831/).
- Discourse announcement. [Python 3.15.0 final is here](https://discuss.python.org/t/python-3-15-0-final-is-here/109415).
- PyPI JSON API, queried 11 December 2026: [numpy](https://pypi.org/project/numpy/), [pandas](https://pypi.org/project/pandas/), [pyarrow](https://pypi.org/project/pyarrow/), [scipy](https://pypi.org/project/scipy/), [polars](https://pypi.org/project/polars/), [polars-runtime-64](https://pypi.org/project/polars-runtime-64/).
- [Free-threading compatibility tracker (py-free-threading.github.io)](https://py-free-threading.github.io/tracking/).
