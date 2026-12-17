---
title: "DuckDB 2.0 LTS and DuckLake 1.1 for Data Architects: Server Mode, a New Parser and a Lakehouse with a SQL Catalog"
layout: post
date: 2026-10-28
description: "What DuckDB 2.0.0 LTS changes for data architects: Quack server mode and CONNECT, the PEG parser, async I/O, NEAREST joins, agent mode, the breaking changes, and DuckLake 1.1 next to Iceberg catalogs."
image: "data_science.jpg"
cover: "covers/duckdb-2-0-ducklake.svg"
categories: ["Database Technology", "Data Engineering"]
---

DuckDB 2.0.0 "Cinnamon Teal" was released on 21 October 2026 as a long-term support (LTS) release. The project calls it "above all a feature release". DuckDB is an in-process analytical database (it runs inside the application as a library, with no server), and the largest change is that it can now also act as a server: the Quack protocol and the new `CONNECT` statement let one instance run queries on another. DuckLake 1.1, a new version of the lakehouse format maintained by the same team, shipped the same day.

This post covers what affects architecture decisions: server mode, the new SQL parser, asynchronous I/O, `NEAREST` joins, the agent mode of the command-line client (CLI), the breaking changes and the support policy. It then looks at DuckLake, a lakehouse format whose catalog is a SQL database, compares it with Iceberg-style catalogs, and ends with an upgrade checklist and open questions. Statuses are as of late October 2026.

All sources are public and linked at the end: the release announcement, the August preview post, the DuckDB 2.0 documentation and the DuckLake site. I did not run or benchmark DuckDB 2.0 or DuckLake 1.1 for this post; the snippets follow the documented syntax but were not run on a live system. Every performance figure quoted is the project's own.

## 1. The release at a glance

The August preview announced "a small number of carefully chosen breaking changes". Sections 2 to 6 cover what is new, sections 7 and 8 the breaking changes and the support policy, and section 9 DuckLake. The announcement also describes features I leave out: a first-class `VARIANT` type for semi-structured data, triggers, data-modifying CTEs, nested schemas, self-hosted extension repositories (still a work in progress) and a C API v2 that is "not yet stable".

## 2. Quack and CONNECT: DuckDB as a server

### 2.1 What Quack is

Quack is DuckDB's native client-server protocol. The documentation says it "turns a DuckDB instance into a server that other DuckDB instances (clients) can connect to over HTTP." It became a core extension in 1.5.3; the 2.0 announcement says the release "ships a polished version of the Quack protocol" and adds the `CONNECT` statement on top.

The default port is 9494 and the server listens on `localhost` only:

```sql
-- Server side, from the docs
CALL quack_serve(token = 'my_token');

-- Client side
ATTACH 'quack:localhost' AS qk (TOKEN 'my_token');
CONNECT qk;
SELECT count(*) FROM events;   -- executes on the server, results stream back
DISCONNECT;
```

In the CLI, `duckdb analytics.duckdb -serve` serves a database file and `duckdb -connect` connects to the local server.

### 2.2 Three ways to be a client

The Quack overview lists three client methods:

- **`ATTACH` then `CONNECT`** (the recommended one): the whole session is routed to the remote. Queries that do not explicitly name another database run on the server.
- **`ATTACH` alone**: the remote appears as one more catalog, queried with qualified names next to local data.
- **`quack_query(uri, query)`**: a stateless function for a single query.

`CONNECT` also accepts PostgreSQL and MySQL connection strings, where a new remote pushdown optimizer, in the announcement's words, "ships queries directly to the remote server instead of pulling tables over the wire":

```sql
-- From the CONNECT docs
CONNECT 'postgres:dbname=mydb host=localhost';
SELECT count(*) FROM orders;   -- runs on the PostgreSQL server
DISCONNECT;
```

### 2.3 Security model

The security page states that a Quack server exposes the full SQL surface of the instance; the defaults only prevent accidental exposure:

- **Network**: binding to a non-local hostname requires `allow_other_hostname = true`, which the announcement calls "only meant for testing". The recommendation is to keep the server on `localhost` behind a TLS-terminating reverse proxy and never expose it directly to the internet.
- **Authentication**: a shared token by default, passed with the `TOKEN` option or a `quack` secret. It can be replaced through the `quack_authentication_function` setting.
- **Authorization**: permissive by default. A callback set in `quack_authorization_function` receives each query and can reject or rewrite it. The docs warn that a regex prefix check is not a robust read-only filter.

There is no built-in user and role model, and the security page does not mention row-level or column-level security. The pages I read do not describe behaviour under many concurrent writers or a high-availability setup. Quack makes DuckDB a shareable query service for a team or an application backend; it does not turn it into a multi-tenant warehouse with governance.

## 3. A new, extensible SQL parser

Until 2.0, DuckDB parsed SQL with a parser derived from PostgreSQL's, generated by YACC/Bison. The default is now a parser based on **PEG** (parsing expression grammars, a way to describe a language as ordered rules that can be composed at run time). It shipped as experimental in 1.5. The documentation gives three benefits: better autocomplete suggestions, error messages with precise source locations, and a grammar that extensions can extend with new rules and new SQL syntax.

The SQL dialect is meant to be unchanged, but the migration guide lists expressions that now return different results without an error:

- `~` and `!~` do partial regex matching, as in PostgreSQL, so `'abc' ~ 'b'` is now `true`.
- Factorial binds more tightly: `2 * 3!` returns `12`, not `720`.
- `X'...'` and `B'...'` literals produce `BLOB` and `BITSTRING` values, not `VARCHAR`.

The old parser remains available as a best-effort fallback:

```sql
INSTALL AND LOAD legacy_parser;
SET enable_legacy_parser = true;
```

## 4. Asynchronous I/O

Previously, a worker thread that needed data issued a read and waited. DuckDB 2.0 works by "issuing reads in the background and keeping multiple requests in flight". The I/O documentation says it helps most when synchronous reads do not saturate the available bandwidth, as on object storage such as S3. It applies to Parquet, to uncompressed seekable UTF-8 CSV files and to DuckDB's own format, including through DuckLake. JSON still uses synchronous I/O.

Two settings control it. `async_threads` sizes a separate pool for blocking I/O (default: four times the system thread count, capped at 256). `read_ahead_depth` controls how many upcoming scan jobs, such as Parquet row groups, are fetched in advance (default `-1`, bounded only by memory; `0` turns it off).

```sql
-- Illustrative, from the I/O docs
SET async_threads = 48;
SET read_ahead_depth = 5;
```

The announcement shows throughput charts but no single headline figure, so I quote none.

## 5. NEAREST joins

A `NEAREST` join, per the docs, "matches each left side row with the top-k right side rows according to a similarity or distance measure." It expresses top-k similarity search (for example finding the closest embeddings, the vectors a model produces to represent text or images) as a join clause. The forms are `NEAREST k BY SIMILARITY expression` (higher is closer) and `NEAREST k BY DISTANCE expression` (lower is closer), optionally prefixed with `APPROX`:

```sql
-- From the FROM clause docs
SELECT q.user_id, t.product_id
FROM users q
    INNER JOIN products t APPROX NEAREST 2
    BY SIMILARITY array_cosine_similarity(q.embedding, t.embedding);
```

The docs say `APPROX` "performs an approximate search, which can be faster for large inputs". They do not state the algorithm, the accuracy trade-off, or whether an index is used. I would measure recall before relying on it.

## 6. Agent mode in the CLI

The CLI now "detects when it is being run by an agent", meaning an AI coding agent that runs shell commands and reads their output. Agent mode turns on when three conditions hold: a known agent environment variable is set (`AI_AGENT` is the example given), standard output is not a terminal, and no output mode flag such as `-csv` or `-json` is present. It can be forced with `-agent` or `-no-agent`.

In this mode, results are compact Markdown tables with a row count footer, errors are JSON on stderr, and large results are truncated explicitly (by default beyond 1,000 rows or 10,000 bytes). The announcement reports that on TPC-H, agent mode "cut the amount of DuckDB output the model had to read by 59%".

A script that parses default CLI output can therefore see a different format when an agent launches it. Scripts should request `-csv` or `-json` explicitly, which also keeps agent mode off.

## 7. Breaking changes

The announcement states: "DuckDB versions before 2.0 cannot read database files created by DuckDB 2.0." DuckDB 2.0 reads and writes older files and leaves them in their original storage version, so the risk lies in new files shared with older processes. The table summarises the migration guide.

| Change | Effect | What to do |
|---|---|---|
| New default storage format (version 69) | Pre-2.0 processes fail with an IO error on files created by 2.0 | Pin the version while 1.x readers remain |
| Single-arrow lambdas (`x -> x + 1`) disabled | Queries fail; syntax and flag removed in 2.1 | Rewrite to `lambda x : x + 1` |
| PEG parser | `~`, `!` and `X'...'` literals behave differently | Search code for these; test with both parsers |
| Errors inside explicit transactions | Any error aborts the transaction until `ROLLBACK` | Review code that continues after an error |
| Integer `//` and `%` by zero | Raise an error, no longer `NULL` | Use `TRY(...)` or `error_on_division_by_zero` |
| S3 credentials in URL parameters | Disabled | Use secrets |
| Python client | Requires Python 3.11 or newer, several API changes | Read the Python migration guide |

Storage pinning is the item I would handle first, because one upgraded writer can lock every older reader out of a shared file:

```sql
-- Keep a new file readable by 1.x
ATTACH 'file.db' (STORAGE_VERSION 'v1.5.6');

-- Temporary escape hatch for old lambdas (removed in 2.1)
SET lambda_syntax = 'enable_single_arrow';
```

Converting an existing file to the new format is an explicit step (`EXPORT DATABASE` with the old binary, `IMPORT DATABASE` with the new one, or `COPY FROM DATABASE`). Also note that `osx_amd64` (Intel macOS) is being phased out, with removal planned for 2.1.

## 8. LTS and support policy

The announcement states: "DuckDB 2.0 is a long-term support (LTS) release with support until at least October 2027." The release calendar describes the general policy: starting with v1.4.0, every other DuckDB version is an LTS edition, with one year of community support. Two exceptions apply now. DuckDB 1.4, the previous LTS, is supported until 17 November 2026. DuckDB 1.5, not an LTS, has its support extended to March 2027.

The migration guide advises that mission-critical workloads consider waiting for the early patch releases, and recommends a shadow system that replays the existing workload on 2.0.0 before production is switched.

## 9. DuckLake: a lakehouse format with a SQL catalog

### 9.1 The design

A **lakehouse format** (or open table format) adds table semantics, such as transactions, snapshots and schema evolution, on top of data files in object storage. Apache Iceberg and Delta Lake store their metadata as files next to the data, and then rely on a **catalog** service to say which metadata file is current. DuckLake's manifesto, published in May 2025, argues that once a database is needed for the catalog anyway, all metadata should live in it. In DuckLake, data stays in Parquet files and every piece of metadata (snapshots, file lists, statistics, schemas) is a row in ordinary SQL tables. A commit is a SQL transaction, which gives ACID transactions across several tables.

DuckLake 1.0 was released on 13 April 2026 as "a production-ready release with guaranteed backward-compatibility". The specification and the extension are MIT-licensed. Small writes can be inlined in the catalog to avoid small files (on by default, with a threshold of 10 rows in 1.0), and deletion vectors follow the Iceberg v3 approach (experimental in 1.0).

```sql
-- From the DuckLake docs: PostgreSQL as the catalog database
INSTALL ducklake;
INSTALL postgres;
ATTACH 'ducklake:postgres:dbname=ducklake_catalog host=localhost' AS my_ducklake
    (DATA_PATH 'data_files/');
USE my_ducklake;
```

The choice of catalog database determines concurrency. A DuckDB file suits a single client. SQLite allows several local clients with one writer at a time. PostgreSQL (12 or newer) is the option the docs recommend for a multi-user lakehouse. MySQL is listed but not recommended.

### 9.2 What 1.1 adds

DuckLake 1.1 was released on 21 October 2026 and requires DuckDB 2.0.0 or later. The new extension still reads and writes 1.0 catalogs, and migration to the 1.1 specification is opt-in:

```sql
ATTACH 'ducklake:metadata.ducklake' AS lake (AUTOMATIC_MIGRATION true);
```

The post advises backing up the catalog and testing first. Features that need the migrated catalog include nested schemas, `VARIANT` inlining for PostgreSQL and SQLite catalogs, and partition transforms that follow the Iceberg convention. Better file pruning and finer compaction control work without migrating.

The post reports "more than 200 bug fixes" since 1.0 and faster catalog operations. On one laptop with a local PostgreSQL 17, attaching and listing 10,000 tables on a PostgreSQL catalog went from 21.8 s to 0.82 s, and committing 100,000 inlined rows from 12.8 s to 0.13 s. A remote catalog adds network latency.

### 9.3 Compared with Iceberg-style catalogs

The DuckLake FAQ gives the right unit of comparison: "DuckLake is similar to Delta Lake with Unity Catalog and Iceberg with Lakekeeper or Polaris." It is a format plus a catalog, not a format alone.

| Question | DuckLake | Iceberg with a REST catalog |
|---|---|---|
| Where metadata lives | Rows in a SQL database | Metadata files in object storage; the catalog tracks the current one |
| Catalog interface | SQL on the catalog database, no separate service | A catalog service with an HTTP API |
| Multi-table transactions | Yes, one SQL transaction | The manifesto says Iceberg and Delta "only really know about a single table" |
| Small, frequent writes | Inlined in the catalog, flushed to Parquet later | Each commit writes new metadata files; compaction needed |
| Access control | Delegated to the catalog database and to storage | Provided by the catalog service |
| Engines | DuckDB is the reference; the 1.0 post lists early DataFusion, Spark, Trino and Pandas implementations | A much wider set of engines and vendors |

Three caveats apply. First, the manifesto is DuckLake's own argument. Second, the catalog database becomes a critical component that needs backups, access rules and capacity planning. DuckLake tables also have no indexes, primary keys, foreign keys, or `UNIQUE` and `CHECK` constraints. Third, ecosystem breadth is the main cost: if several engines from different vendors must write the same tables, Iceberg remains the safer choice as of late October 2026. The two are not exclusive: the FAQ says data can be copied from DuckLake to Iceberg, and DuckDB 2.0 also improves its Iceberg and Delta extensions.

## 10. Adoption guidance

### 10.1 When to adopt

- **New projects**: start on 2.0, the LTS line.
- **Workloads on 1.4**: support ends on 17 November 2026. Move to 2.0 after a shadow run, or to 1.5 as an intermediate step.
- **Workloads on 1.5 with shared database files**: no urgency before March 2027. Upgrade readers first and pin `STORAGE_VERSION` until every process runs 2.0.
- **Quack**: for a team server or application backend on a private network, behind a reverse proxy. Not a substitute for a warehouse with users and roles.
- **DuckLake**: when DuckDB is the main engine, a PostgreSQL catalog can be operated properly, and small writes or multi-table transactions matter. Prefer Iceberg when engine diversity comes first.

### 10.2 Upgrade checklist

1. Read the full migration guide, not only this summary.
2. Inventory every process that opens each shared database file, with its DuckDB version.
3. Search SQL for `->` lambdas, `~`, `!~`, `!`, `X'...'`, `//` and `%`.
4. Review code that continues after an error inside an explicit transaction.
5. Replace S3 URL parameters with secrets; check Python versions.
6. Make scripts that parse CLI output request `-csv` or `-json` explicitly.
7. Run the workload on a shadow system with 2.0.0 and compare results, not only run times.
8. Convert files to the new storage format one by one, keeping the old file until validated.
9. For DuckLake, back up the catalog, upgrade the extension first, and enable `AUTOMATIC_MIGRATION` only after testing.

### 10.3 Open questions

Open questions remain. How Quack behaves under many concurrent writers, and what a high-availability setup looks like, is not described in the pages I read. The algorithm and accuracy of `APPROX NEAREST` are not documented. The async I/O gains will depend on storage, network and file layout. For DuckLake, the maturity of the non-DuckDB implementations and the behaviour of a remote PostgreSQL catalog under heavy concurrent commits will only become clear from production reports.

## Sources

- [Announcing DuckDB 2.0.0 (official announcement, 21 October 2026)](https://duckdb.org/2026/10/21/announcing-duckdb-200)
- [A Preview of DuckDB v2.0 (17 August 2026)](https://duckdb.org/2026/08/17/duckdb-20-highlights)
- [Migrating to DuckDB 2.0 (migration guide)](https://duckdb.org/docs/2.0/operations_manual/migration.html)
- [DuckDB release calendar and support policy](https://duckdb.org/release_calendar)
- [Quack Remote Protocol: overview](https://duckdb.org/docs/2.0/quack/overview)
- [Quack security](https://www.duckdb.org/docs/2.0/quack/security)
- [CONNECT and DISCONNECT statements](https://duckdb.org/docs/2.0/sql/statements/connect.html)
- [CLI arguments](https://duckdb.org/docs/2.0/clients/cli/arguments.html)
- [CLI agent mode](https://duckdb.org/docs/2.0/clients/cli/agent_mode.html)
- [PEG parser](https://duckdb.org/docs/2.0/sql/peg_parser.html)
- [Asynchronous I/O](https://duckdb.org/docs/2.0/data/io.html)
- [FROM and JOIN clauses, including NEAREST joins](https://duckdb.org/docs/2.0/sql/query_syntax/from)
- [Storage versions and format](https://duckdb.org/docs/2.0/internals/storage.html)
- [DuckLake extension (DuckDB 2.0 docs)](https://duckdb.org/docs/2.0/core_extensions/ducklake.html)
- [DuckLake v1.0 announcement (13 April 2026)](https://ducklake.select/2026/04/13/ducklake-10/)
- [What's New in DuckLake 1.1 (21 October 2026)](https://ducklake.select/2026/10/21/ducklake-11/)
- [DuckLake manifesto](https://ducklake.select/manifesto/)
- [DuckLake FAQ](https://ducklake.select/faq)
- [DuckLake: introduction to the DuckDB extension](https://ducklake.select/docs/stable/duckdb/introduction)
- [DuckLake: choosing a catalog database](https://ducklake.select/docs/stable/duckdb/usage/choosing_a_catalog_database)
- [DuckLake: unsupported features](https://ducklake.select/docs/stable/duckdb/unsupported_features)
