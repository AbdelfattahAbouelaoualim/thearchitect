---
title: "dbt v2 at the End of 2026: What the Rust Engine (Formerly Fusion) Changes, and How to Migrate"
layout: post
date: 2026-12-11
description: "The dbt Fusion engine became generally available as dbt v2 in September 2026. What the Rust engine changes, how the licensing split works, BigQuery support, and a migration checklist from dbt Core 1.x."
image: "data_science.jpg"
cover: "covers/dbt-fusion-engine-2026.svg"
categories: ["Data Engineering", "Analytics Engineering"]
---

For most of its history, dbt was a Python program that rendered Jinja templates into SQL and sent that SQL to a warehouse. It did not understand the SQL it produced: a typo in a column name surfaced only when the warehouse rejected the query. In May 2025, dbt Labs announced the **dbt Fusion engine**, a rewrite in Rust that parses and analyses SQL itself. In September 2026 that engine reached general availability under a new name: it is now simply **dbt v2**, and the Python implementation is **dbt v1**.

The naming changed several times along the way (Fusion, dbt Core v2, dbt OSS, dbt v2), and older pages, the archived GitHub repository and press coverage do not always agree on status or licensing. This post sorts that out: what the new engine does differently, how it is licensed and distributed, where adapter support stands (with a focus on BigQuery), what breaks when you migrate from dbt Core 1.x, and when it makes sense to switch.

All sources are public dbt Labs documentation, blog posts, the licensing FAQ and the joint Fivetran/dbt Labs press release, linked at the end. Performance figures are vendor-reported; I did not benchmark dbt v2, and the code snippets below are illustrative, copied in form from the official docs and not run against a live project.

## 1. Status: what is GA, and since when

The sources conflict on the surface, so it helps to lay out the dated record.

| Date | Event | Source |
|---|---|---|
| May 28, 2025 | "Path to GA" post: Fusion in beta on Snowflake, other adapters to follow, GA targeted "later this year" | dbt docs blog |
| June 1, 2026 | First **alpha** of dbt Core 2.0, built on Fusion code relicensed to Apache 2.0; dbt-fusion repository archived | dbt docs blog |
| August 2026 | "dbt Core 2.0 is now available in beta" | dbt release notes |
| September 16, 2026 | "dbt v2.0 is GA" (dbt Summit); Fivetran/dbt Labs press release makes dbt v2 and dbt State generally available | dbt docs blog, Fivetran press release |
| October 2026 | In Studio, the "v2 Stable" option "no longer shows a Preview label. dbt v2 is generally available." | dbt release notes |

So, as of December 2026, **dbt v2 is generally available**, according to the official release notes and the GA blog post. The "Path to GA" post had aimed for GA in 2025; it arrived about a year later than that target. Three things explain the "Preview" and "Beta" labels you may still see:

- Pages and builds that predate September 2026 (the archived `dbt-fusion` README still says "the dbt Fusion Engine is in Beta!").
- The Studio IDE kept a Preview label on the v2 track until October 2026.
- Newer minor versions are pre-release: the docs version selector lists "2.1 (beta)" alongside the GA 2.0 line, and some adapters are not GA (section 4).

dbt v1 is not going away soon. The dbt Labs post comparing dbt and dbt OSS says dbt Core 1.13 will be the last 1.x minor release that adds meaningful functionality, with security and installation patches continuing beyond the usual one-year window; it mentions an expected support horizon of 3 to 5 years, with advance notice before end-of-life.

## 2. What the Rust engine changes

### 2.1 SQL comprehension and static analysis

In dbt v1, "compilation" meant rendering Jinja into SQL text. dbt v2 does that too, then adds a second phase. In the docs' words, it "completes a second phase: *static analysis*, producing and validating a logical plan for every rendered query in the project." A **logical plan** is the tree of relational operations (scans, joins, projections, aggregations) a query compiler builds before execution. Producing one requires knowing the warehouse's SQL dialect and the column names and types of every input, which is why the engine can catch errors before a query is sent.

Static analysis is controlled by the `static_analysis` config, with three modes:

- `baseline` (the default): analyses SQL, but "all static analysis findings are warnings, not errors." The docs recommend it as the starting point for teams coming from dbt v1.
- `strict`: "Statically analyze all SQL before execution begins." This unlocks column-level lineage and detection of data type and function signature errors. The docs state that strict runs require authentication with `dbt login`; unauthenticated runs fall back to baseline.
- `off`: skips analysis on a model and its descendants.

Modes cascade through the DAG: "A model can't be stricter than its parents." The docs suggest starting strict on clean staging models while keeping marts on baseline:

```yaml
# dbt_project.yml (illustrative, from the docs)
models:
  jaffle_shop:
    staging:
      +static_analysis: strict
    marts:
      +static_analysis: baseline
```

There are known gaps. Models built on introspective queries (macros that query the warehouse at compile time, such as `dbt_utils.unpivot`) can render to invalid SQL when the introspection returns nothing, and v2 then flags them. Custom materializations that change a table's schema can mislead the inferred schema; the docs advise `static_analysis: off` for those models, which also disables analysis downstream. The "new concepts" page lists unsupported types and functions for strict mode (for example `STRUCT`, `ARRAY` and `GEOGRAPHY` in the Snowflake function support list).

### 2.2 Compile and parse speed

dbt Labs reports large speedups but has not published a reproducible benchmark suite. The figures available:

- The GA post: "My benchmarking project with 10k nodes takes 70 seconds to compile on dbt 1.12.0, and just 17 seconds on dbt v2," and "projects that used to take 20 minutes to parse now complete in less than one," with "2x or more faster compilation" expected for normal-sized projects.
- The press release: v2 "parses a 10,000-model project up to 10x faster than v1."
- The "Path to GA" post had set a target of full-project compilation "at least twice as fast for many projects."

Treat these as vendor claims on dbt Labs' own projects. Warehouse execution time does not change: the engine speeds up parsing, compilation and analysis, not the queries themselves.

### 2.3 Language server and editor experience

Because the engine understands SQL, it can power an editor. dbt Labs ships a free **dbt VS Code extension** (also usable in Cursor) backed by what dbt Labs calls the dbt LSP, a Language Server Protocol implementation. Features listed in the docs include inline errors, autocomplete, hover information, CTE result previews and tracing model and column definitions. Which features you get depends on the static analysis mode, not on your account: syntax errors and CTE previews work in baseline; column-level lineage requires strict.

A related addition is `dbt lint`, a built-in SQL linter that replaces SQLFluff in v2 environments (the July 2026 release notes say v2 runs invoke `dbt lint` instead of SQLFluff, and v2 virtual environments do not include SQLFluff). A dbt Labs blog post claims it is "40 to 250 times faster than standard SQLFluff on the same project," without naming the project. If your CI depends on SQLFluff's exact output, expect differences.

### 2.4 State-aware orchestration: dbt State

**dbt State** (announced June 1, 2026 as the successor to "state-aware orchestration", GA since September 16, 2026) decides, for each selected node, whether to:

- **skip** it, if the object exists in the target schema, its logic has not changed, and it is not yet due under its `lag_tolerance`;
- **clone** it from another environment where an object with identical logic and fresh data already exists;
- **build** it normally, deferring unselected upstream nodes.

Change detection compares rendered SQL by default. dbt State is a hosted, usage-based service: it "requires a dbt platform account for authentication, even if you run dbt locally," and the release notes say self-serve billing is "per target table that dbt State reuses each day, not per dbt platform seat." The dbt Labs recap says it runs on dbt v1.7 through v2. Python models are always rebuilt. dbt Labs cites customer compute reductions (for example a 25% saving on job run time and BigQuery compute reported by one customer); these are vendor-published case figures.

## 3. Licensing and distribution

This is where press coverage is least reliable. The September 16 press release says "Both versions remain Apache 2.0-licensed." The licensing documentation is more precise, and it describes three distributions:

| Distribution | Install | License | Notes |
|---|---|---|---|
| **dbt v2** ("dbt") | `pip install dbt` (Homebrew, winget, curl also offered) | dbt Product Licensing Agreement (proprietary) | Free to use; no account required. Includes SQL comprehension, `dbt lint`, the LSP. Some features unlock with a free or paid dbt platform login |
| **dbt OSS** | `pip install dbt-oss` | Apache 2.0 | The open-source subset of the Rust engine, in the public dbt repository |
| **dbt v1** (formerly dbt Core 1.x) | `pip install dbt-core` (to migrate to `dbt-oss` over time) | Apache 2.0 | Python implementation, still maintained |

The docs state it plainly: "dbt v2 is proprietary to dbt Labs, made available under the dbt Product Licensing Agreement," and it "builds on dbt OSS and extends it with additional proprietary capabilities." The press release's Apache wording is accurate for dbt v1 and dbt OSS, not for the full v2 binary.

What about **ELv2** (the Elastic License 2.0, a source-available license that forbids offering the software as a managed service)? It applied to the Fusion era: the archived `dbt-fusion` README says "Most code is licensed under ELv2." On June 1, 2026, the code dbt Labs had committed to publishing under ELv2 was relicensed to Apache 2.0 and moved into the main repository, and the licensing FAQ removed ELv2 references. The FAQ says ELv2's competition restriction was dropped; the new agreement instead requires that hosts not circumvent the dbt platform login or hide license notices. Since September 15, 2026, the VS Code extension falls under the same Product Licensing Agreement.

In practice: if your organisation requires OSI-approved licenses for everything in the build chain, use dbt OSS or stay on v1, and accept that SQL comprehension, `dbt lint` and the LSP are not in dbt OSS. Otherwise, have legal review the Product Licensing Agreement itself; I have summarised the FAQ, not the agreement text.

## 4. Adapter support, with a focus on BigQuery

v2 adapters are built on ADBC (Arrow Database Connectivity) drivers that dbt Labs maintains, and they ship inside the binary: no separate `dbt-bigquery` install. As of the supported data platforms page (December 2026):

| Adapter | v2 lifecycle |
|---|---|
| Snowflake, BigQuery, Databricks, Redshift | Generally available |
| DuckDB (CLI only) | Generally available |
| Apache Spark (CLI only) | Public preview |
| ClickHouse | Beta |
| Athena, Fabric, Postgres | "Coming soon" (dbt Summit recap) |

The docs note that "an adapter can reach GA in the dbt platform before it reaches GA for local use." Custom or community adapters are not supported: the "Path to GA" post explained that drivers must be signed by dbt Labs. If you run on Postgres, Trino or a community adapter, v2 is not an option yet.

For **BigQuery** specifically, from the docs and release notes:

- Authentication: service account or user token, native OAuth, and workload identity federation.
- Threads: unlike Snowflake and Databricks, where v2 manages parallelism and `threads` acts as a cap, BigQuery respects user-set threads, and `--threads 0` enables dynamic optimization.
- November 2026 fixes: model- and connection-level BigQuery reservations; incremental models updated in place again; `cluster_by` no longer causes unnecessary rebuilds; faster source freshness. December 2026: dataset location is read via the BigQuery API instead of `INFORMATION_SCHEMA`, avoiding its rate limit. Given how many BigQuery fixes landed this autumn, read the release notes before upgrading.
- Python models are supported on BigQuery in v2 (with `submission_method="bigframes"` in the docs example, or Dataproc).
- With dbt State, models on external sources such as Google Sheets always rebuild unless you set `loaded_at_field` or `loaded_at_query`.

## 5. Migrating from dbt Core 1.x

The upgrade guide's central requirement is to **resolve all deprecation warnings** first, including those introduced in 1.10. dbt Labs recommends moving to dbt 1.12 and testing with the opt-in `--use-v2-parser` flag, which checks parser compatibility without changing any other v1 behavior.

The main breaking changes listed in the guide:

- **Strict validation**: misspelled configs, unknown YAML keys and duplicate config keys are errors.
- **Parse-time failures** for nonexistent macros, undefined generic tests and undefined `var()` values, which v1 caught only at compile or run time.
- `--models` / `-m` now error; use `--select` / `-s`.
- `config.get()` no longer reads `meta` keys; use `config.meta_get()`.
- `dbt build` runs all unit tests first.
- Seeds may infer dates and timestamps; pin `column_types` if you need text.
- Tooling that parses v1 log output may break (listed as a limitation on the supported features page).

**dbt-autofix** handles much of the mechanical work: moving property-level configs under `config:`, moving custom keys to `meta:`, adding `+` prefixes, replacing `-m` in commands. Commands from its README:

```bash
# Preview, then apply, deprecation fixes (illustrative)
uvx dbt-autofix deprecations --dry-run
uvx dbt-autofix deprecations

# Check package compatibility with v2 and upgrade packages.yml
uvx dbt-autofix packages --dry-run
```

Run it on a branch and review the diff. Common packages (`dbt_utils`, `audit_helper`, `dbt_external_tables`, `dbt_project_evaluator`) are listed as compatible; other packages may fail to parse.

Migration does not have to be a cutover. v2 writes a manifest compatible with v1, so the guide says `state:modified` and `--defer` work across mixed environments. You can move CI or development to v2 while production stays on v1.

## 6. Practical guidance

**Good reasons to adopt v2 now:**

- Large projects where parse and compile time slow down development or CI.
- Teams on Snowflake, BigQuery, Databricks or Redshift that want compile-time SQL validation and the editor experience.
- Teams interested in dbt State to cut redundant builds, accepting a hosted, usage-billed dependency.

**Reasons to wait or stay on v1:**

- Your warehouse adapter is not GA in v2 (Postgres, Trino, Athena, Fabric, community adapters).
- A strict open-source-only policy, and dbt OSS lacks features you want.
- Heavy reliance on custom materializations, introspective macros, SQLFluff output or v1 log parsing.

**Adoption checklist:**

1. Upgrade to dbt 1.12, clear all deprecation warnings, run with `--use-v2-parser`.
2. Run `dbt-autofix deprecations` and `dbt-autofix packages` with `--dry-run`, then apply on a branch.
3. Choose the distribution (`dbt` vs `dbt-oss`) after a license review.
4. Run v2 in development and CI with `static_analysis: baseline`; fix warnings; compare outputs against v1 builds.
5. Move clean models to `strict` gradually.
6. Switch production jobs, keeping v1 available for rollback; cross-version deferral makes this low-risk.
7. Evaluate dbt State separately: it is a billed service with its own trade-offs.

**Open questions:** no independent benchmarks are available; strict mode's dialect coverage is still incomplete; the split between free, login-gated and paid features may shift; and the v2.1 line is in beta.

## Sources

- [dbt v2.0 is GA (dbt Labs, September 16, 2026)](https://docs.getdbt.com/blog/dbt-v2-is-ga)
- [dbt release notes](https://docs.getdbt.com/docs/dbt-versions/release-notes)
- [What's the difference between dbt and dbt OSS? (September 16, 2026)](https://docs.getdbt.com/blog/comparing-dbt-and-dbt-oss)
- [dbt Core v2 is here (June 1, 2026)](https://docs.getdbt.com/blog/dbt-core-v2-is-here)
- [Path to GA: dbt Fusion engine (May 28, 2025)](https://docs.getdbt.com/blog/dbt-fusion-engine-path-to-ga)
- [Upgrading to dbt v2](https://docs.getdbt.com/docs/dbt-versions/dbt-upgrade/upgrading-to-v2)
- [New concepts in dbt v2](https://docs.getdbt.com/docs/fusion/new-concepts)
- [About static analysis](https://docs.getdbt.com/docs/build/about-static-analysis?version=2)
- [Supported features (dbt v2)](https://docs.getdbt.com/docs/dbt/supported-features)
- [Supported data platforms](https://docs.getdbt.com/docs/supported-data-platforms)
- [Python models (v2)](https://docs.getdbt.com/docs/build/python-models?version=2)
- [About dbt State](https://docs.getdbt.com/docs/deploy/dbt-state-about?version=2)
- [dbt licensing (docs)](https://docs.getdbt.com/docs/dbt-licensing)
- [dbt Licensing FAQ](https://www.getdbt.com/licenses-faq)
- [Everything we announced at dbt Summit (dbt Labs, September 16, 2026)](https://www.getdbt.com/blog/dbt-summit-2026-product-announcements)
- [dbt v2 SQL engine linting (dbt Labs blog, October 27, 2026)](https://www.getdbt.com/blog/dbt-v2-sql-engine-linting-250x-faster)
- [dbt-labs/dbt-autofix (GitHub)](https://github.com/dbt-labs/dbt-autofix)
- [dbt-labs/dbt-fusion (GitHub, archived)](https://github.com/dbt-labs/dbt-fusion)
- [Fivetran and dbt Labs press release, dbt Summit 2026 (September 16, 2026)](https://www.fivetran.com/press/fivetran-dbt-labs-announces-new-capabilities-to-make-enterprise-data-agent-ready-at-dbt-summit-2026)
