---
title: "Apache Iceberg V3 on Google Cloud Lakehouse: What the Spec Adds and What Is Actually Supported"
layout: post
date: 2026-12-11
description: "What Iceberg format version 3 adds, which parts Google Cloud's Lakehouse runtime catalog supports as of December 2026, and the trade-offs around deletes, compaction and BigQuery writes."
image: "cloud.jpg"
cover: "covers/iceberg-v3-google-cloud-lakehouse.svg"
categories: ["Data Architecture", "Data Engineering", "GCP"]
---

Apache Iceberg is an open table format: a set of rules for describing a table as a tree of metadata files that point to immutable data files (usually Parquet) in object storage. Any engine that follows the rules can read and write the same table. The format is versioned, and version 3 (V3) is the latest one the Iceberg community has formally adopted. It brings new data types, column default values, row lineage and a new way of recording deletes.

On Google Cloud, the managed service for Iceberg tables used to be called BigLake. On 20 April 2026, Google renamed BigLake to **Lakehouse**, and the BigLake metastore to **Lakehouse runtime catalog**. The API, CLI and IAM names did not change, so you will still see `biglake.googleapis.com` and `roles/biglake.admin` everywhere. This post covers what the V3 spec adds, which of those features the Lakehouse runtime catalog supports as of December 2026, how the table types compare, and what this means for deletes, compaction and upgrades from V2.

All sources are public (the Iceberg spec, Iceberg release notes and Google Cloud documentation) and are linked at the end. The code examples are taken from or modelled on the official docs; I did not run them against a live system, and I did not benchmark anything.

## 1. A short refresher on Iceberg format versions

An Iceberg table is described by a `metadata.json` file listing the schema, partition spec and **snapshots**; each snapshot points, through manifests, to data files. A commit writes new files, then atomically swaps the pointer to a new `metadata.json` in the **catalog**, the service that tracks the current metadata file.

The format version is incremented when a change "will break forward-compatibility". Per the spec, versions 1, 2 and 3 "are complete and adopted by the community", while version 4 "is under active development and has not been formally adopted." V2 added row-level deletes through **delete files**: *position deletes* (file path plus row position) and *equality deletes* (rows matching column values, such as `id = 5`).

## 2. What Iceberg V3 adds

The spec lists six headline changes for V3:

| V3 feature | What it means |
|---|---|
| New data types | `variant`, `geometry`, `geography`, `unknown`, `timestamp_ns`, `timestamptz_ns` |
| Default values | `initial-default` and `write-default` on fields |
| Multi-argument transforms | Partition and sort fields can reference several source columns (`source-ids`) |
| Row lineage | Every row gets a stable `_row_id` and a `_last_updated_sequence_number` |
| Binary deletion vectors | Deleted rows stored as a bitmap per data file, in Puffin files |
| Table encryption keys | An `encryption-keys` list in table metadata |

### 2.1 New types

- **`variant`** stores semi-structured data, "similar to JSON with a wider set of primitive values" (dates, timestamps, binary, decimals), with a binary encoding defined by the Parquet project.
- **`geometry(C)`** and **`geography(C, A)`** store OGC geospatial features. `C` is the coordinate reference system (default `OGC:CRS84`); `geometry` uses planar calculations, while `geography` uses an edge interpolation algorithm `A`, `spherical` by default.
- **`timestamp_ns`** and **`timestamptz_ns`** add nanosecond precision.
- **`unknown`** is a placeholder type for a column whose type is not yet known. It must be optional, always null, and it is not stored in data files.

### 2.2 Default values

V3 adds two defaults per field. `initial-default` fills the value "for all records that were written before the field was added", and `write-default` fills it for new records when the writer does not supply a value. The point is that adding a column with a default does not require rewriting existing data files. Columns of type `unknown`, `variant`, `geometry` and `geography` must default to null.

### 2.3 Row lineage

In V3, a table "must track row lineage fields for all newly created rows". Two hidden columns are defined:

- `_row_id`: a unique long identifier for every row in the table, assigned when the row is first added.
- `_last_updated_sequence_number`: the sequence number of the commit that last changed the row.

Both are assigned by **inheritance**: writers leave them null and readers derive them from file metadata, which avoids rewriting files when a commit is retried. When a row moves to another file (during compaction, for example), writers must copy its existing `_row_id`. This lets downstream jobs detect new or modified rows without comparing full contents.

One limit is written into the spec: row lineage "does not track lineage for rows updated via Equality Deletes", because those writers never read the old row. Such updates look like a delete plus a brand new row.

### 2.4 Deletion vectors

This is the change with the most operational impact. In V2, a merge-on-read delete writes a position delete file that can reference many data files, and readers must join these files against data at query time. V3 replaces this with **deletion vectors (DVs)**: "a binary representation of deletes for a single data file that is more efficient at execution time than position delete files."

The rules that matter:

- A DV is a bitmap (a collection of Roaring bitmaps) where bit P set means row P is deleted. DVs are stored as `deletion-vector-v1` blobs in **Puffin** files, Iceberg's container format for auxiliary data.
- There can be **at most one DV per data file per snapshot**. Writers must merge new deletes into the existing vector instead of piling up delete files.
- "Writers are not allowed to add new position delete files to v3 tables." Equality deletes are still allowed in V3 (V4 plans to forbid them).

### 2.5 What happens when you upgrade a V2 table to V3

The spec is explicit on two points:

- **Existing position delete files remain valid.** They "must be merged into the DV for a data file when one is created". Position delete files that cover several data files stay in metadata until all their deletes have been replaced by DVs.
- **Old rows have no row IDs.** On upgrade, `next-row-id` starts at 0 and existing snapshots are untouched, so `_row_id` reads as null for snapshots taken before the upgrade. The first commit after the upgrade assigns row IDs to existing data files.

Library support arrived gradually: the Iceberg release notes list deletion vector read and write in 1.8.0 (February 2025), row lineage for all V3 tables and a Spark change to "Rewrite V2 deletes to V3 DVs" in 1.9.0 (April 2025), and Spark geometry and geography mapping in 1.12.0 (September 2026). Library support does not mean a managed service exposes every feature, as the next sections show.

## 3. Lakehouse on Google Cloud: catalogs and table types

The Lakehouse runtime catalog exposes Iceberg tables through an **Iceberg REST catalog endpoint**, an implementation of the open Iceberg REST Catalog API. Google recommends it for new catalogs and positions the older "Custom Apache Iceberg catalog for BigQuery" as an earlier integration. The same catalog also offers a **Hive metastore endpoint** (GA since 14 October 2026), but tables behind it are plain Hive and Spark tables, not Iceberg tables.

There are two kinds of Iceberg tables to keep apart. The comparison below is taken from Google's "Iceberg table capabilities comparison" table:

| Capability | Iceberg tables in the Lakehouse runtime catalog | Iceberg tables managed by BigQuery |
|---|---|---|
| Catalog | Lakehouse runtime catalog (REST compatible) | BigQuery |
| Open source engine writes | GA | Not supported |
| Open source engine reads | GA | GA |
| Visible through the REST endpoint | Yes | Yes (read-only) |
| BigQuery DML | Preview | GA |
| Automatic table management | Preview | GA |
| BigQuery Storage Write API streaming | Not supported | GA |
| Multi-statement transactions | Not supported | GA |
| Time travel from BigQuery | 7 days | 7 days |
| Snapshot rollback | Supported | Not supported |

In short: if BigQuery is the main writer, BigQuery-managed tables are more mature; if Spark, Flink or Trino write and BigQuery mostly reads, use the Lakehouse runtime catalog, which Google recommends "for most open lakehouse workloads".

## 4. V2 is GA, V3 is Preview, and only parts of V3

As of December 2026, the Lakehouse documentation states: "Apache Iceberg V2 tables (GA) and V3 tables (Preview) are supported. Iceberg V1 tables aren't supported." V1 tables must be upgraded first, for example with Spark: `ALTER TABLE ... SET TBLPROPERTIES ('format-version'='2')`.

Within V3, only two features are supported, both Preview:

| V3 feature | Lakehouse runtime catalog (December 2026) |
|---|---|
| Binary deletion vectors | Preview (release note dated 11 June 2026) |
| `geography` type | Preview (release note dated 10 December 2026) |
| `variant`, `timestamp_ns`, `geometry`, `unknown` | Not supported |
| Column default values | Not supported |
| Row lineage | Not supported |

Google's deletion vector guide lists these limits explicitly. Row lineage stands out, since the spec makes it mandatory for V3 writers; I found no Google document explaining how this interacts with engines that write lineage fields.

For the `geography` type, the guide requires BigQuery, or Spark 4.1 or later with Iceberg 1.12 or later. It notes that Iceberg 1.11 and earlier "can't read Parquet files that use the Parquet `GEOGRAPHY` logical type, such as files that BigQuery writes", and that BigQuery reads only 2D coordinates.

## 5. Interoperability through the REST catalog

Any engine that speaks the Iceberg REST protocol can connect. Google lists BigQuery, Managed Service for Apache Spark, open source Spark, Flink and Trino, and third-party engines such as Snowflake. The Spark configuration in Google's deletion vector guide looks like this (shortened; placeholders in capitals):

```bash
# Illustrative, from the Google Cloud docs; not run on a live system
spark-sql \
  --packages org.apache.iceberg:iceberg-spark-runtime-3.5_2.12:1.10.1,org.apache.iceberg:iceberg-gcp:1.10.1 \
  --conf spark.sql.extensions=org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions \
  --conf spark.sql.catalog.CATALOG_NAME=org.apache.iceberg.spark.SparkCatalog \
  --conf spark.sql.catalog.CATALOG_NAME.type=rest \
  --conf spark.sql.catalog.CATALOG_NAME.uri=https://biglake.googleapis.com/iceberg/v1/restcatalog \
  --conf spark.sql.catalog.CATALOG_NAME.warehouse=WAREHOUSE_PATH \
  --conf spark.sql.catalog.CATALOG_NAME.header.x-goog-user-project=PROJECT_ID \
  --conf spark.sql.catalog.CATALOG_NAME.rest.auth.type=org.apache.iceberg.gcp.auth.GoogleAuthManager \
  --conf spark.sql.catalog.CATALOG_NAME.io-impl=org.apache.iceberg.gcp.gcs.GCSFileIO
```

BigQuery addresses the same table with a four-part name, `PROJECT_ID.CATALOG_NAME.NAMESPACE.TABLE`. Two details matter for multi-engine setups:

- **Credential vending.** In this mode the catalog hands short-lived storage credentials to the engine, so users do not need direct Cloud Storage permissions. It is required for automatic table management. When row-level or column-level security is set on a table, the REST endpoint returns `403 Forbidden` for credential requests from principals that lack unmasked, unfiltered access. Open source engines cannot bypass BigQuery's policies by reading the files directly.
- **Data limits.** Only Parquet data files are supported, custom data and metadata paths are not allowed, and `metadata.json` is limited to 1 MB unless you request an increase.

## 6. Operations: deletes, compaction and the merge-on-read tension

### 6.1 Writing deletion vectors

To get DVs, the table must be V3 and use **merge-on-read** for deletes, updates and merges. Google's example (Spark SQL):

```sql
-- Illustrative, from the Google Cloud docs; not run on a live system
CREATE TABLE my_namespace.mytable_v3 (
  id BIGINT, city STRING, state STRING
) TBLPROPERTIES (
  'format-version'='3',
  'write.delete.mode'='merge-on-read',
  'write.update.mode'='merge-on-read',
  'write.merge.mode'='merge-on-read'
);

-- Upgrade an existing V2 table (no downgrade possible)
ALTER TABLE my_namespace.mytable_v2 SET TBLPROPERTIES ('format-version' = '3');
```

On small tables Spark may fall back to copy-on-write and write no DV; check for `.puffin` files and `added-dvs` in the snapshot summary. Google presents DVs as a fit for high-volume CDC pipelines and for GDPR erasure requests, where you delete individual records without rewriting whole files.

### 6.2 Google-managed table management

Automatic table management (Preview) runs compaction ("coalesce") and snapshot expiration in the background. The documented behaviour:

- Files are eligible when their average uncompressed size is below 50% of a 256 MB target; tables under about 1 GB are skipped. Coalesce yields to running DML but is forced every 24 hours when data is eligible.
- Snapshots are expired according to `history.expire.max-snapshot-age-ms` (default 5 days, maximum 30, recommended maximum 7).
- Orphan files are **not** cleaned up, and snapshot expiration is skipped entirely if the table uses tags or branches. Coalesce does not preserve z-order or sort layouts.
- Jobs run in your project, consume compute and appear in BigQuery's `INFORMATION_SCHEMA.JOBS`.

### 6.3 The tension

This is the most important point in the post. The "Configure table options" page says managed capabilities (BigQuery DML and table management) are not supported for tables with **format-version 3**, nor for **merge-on-read** tables. Only V2 tables in copy-on-write mode qualify. The deletion vector guide says the same from the other side: "BigQuery writes and automatic table maintenance aren't supported for V3 tables that have binary deletion vectors enabled."

The newer `geography` guide (December 2026) partly relaxes this: it shows BigQuery writes and automatic maintenance on V3 tables with `GEOGRAPHY` columns, but only in copy-on-write mode. The documentation is not fully consistent here, which is normal for Preview features but means you should test your exact table configuration.

In practice, as of December 2026 you choose one of two models per table:

1. **V3 with deletion vectors**: cheap row-level deletes from Spark, Flink or Trino. You run compaction and snapshot expiration yourself, and BigQuery stays a reader.
2. **V2 (or copy-on-write V3) with managed capabilities**: BigQuery DML plus Google-run compaction, at the cost of rewriting whole files on every delete or update.

Since only one DV is allowed per data file, DVs keep read-time overhead bounded. They do not remove the need for compaction: deleted rows still occupy space in data files until they are rewritten. With open source Spark, `rewrite_data_files` has `delete-ratio-threshold` (default 0.3) and `delete-file-threshold` options to target files with many deletes. Orphan file removal is your job in both models; Google's docs warn that `remove_orphan_files` can delete files still read by long-running queries if `older_than` is too short.

## 7. Practical guidance

**When V3 on Lakehouse makes sense today**

- Frequent row-level deletes or upserts from open source engines (CDC, GDPR erasure), where you already run your own maintenance jobs.
- Geospatial data that both BigQuery and Spark must read and write, accepting the 2D-only limit in BigQuery.

**When to stay on V2 for now**

- You want BigQuery DML and Google-managed compaction on the same table.
- You need `variant`, nanosecond timestamps, default values or row lineage. The spec defines them, but the Lakehouse runtime catalog does not support them yet.
- You need GA support. V3 is Preview, under the Pre-GA Offerings Terms.

**Migration checklist (V2 to V3)**

1. Check that every engine reading the table supports V3. A format version bump means older readers are not expected to read the table correctly. For DVs, Google's examples use Iceberg 1.10.1 with Spark 3.5; for `geography`, Spark 4.1 with Iceberg 1.12.
2. Confirm the table does not rely on managed capabilities. Upgrading a managed table to V3 with merge-on-read takes it out of BigQuery DML and automatic maintenance.
3. Upgrade with an open source engine. BigQuery cannot change `table_format_version` after creation. There is no downgrade.
4. Set the three `write.*.mode` properties to `merge-on-read` if you want DVs.
5. Expect no row IDs for pre-upgrade snapshots, and plan for remaining V2 position delete files: they stay valid and are merged into DVs over time.
6. Put compaction, snapshot expiration and orphan cleanup on a schedule.

**Open questions**

- No date is published for BigQuery writes and managed maintenance on merge-on-read V3 tables, or for row lineage support.
- Some Google pages still contradict each other (for example on BigQuery DDL and fine-grained access control for REST catalog tables). The release notes and the "Compare table types" page are the most current references I found.

## Sources

- Apache Iceberg. [Iceberg Table Spec](https://iceberg.apache.org/spec/) (format versions, V3 types, default values, row lineage, deletion vectors, Appendix E).
- Apache Iceberg. [Releases](https://iceberg.apache.org/releases/) (1.8.0, 1.9.0, 1.10.x, 1.11.0, 1.12.0 notes).
- Apache Iceberg. [Spark Procedures](https://iceberg.apache.org/docs/latest/spark-procedures/) (`rewrite_data_files`, `rewrite_position_delete_files`, `remove_orphan_files`).
- Google Cloud. [Lakehouse release notes](https://docs.cloud.google.com/lakehouse/docs/release-notes).
- Google Cloud. [Overview of Apache Iceberg tables (manage tables)](https://docs.cloud.google.com/lakehouse/docs/manage-tables).
- Google Cloud. [Compare table types](https://docs.cloud.google.com/lakehouse/docs/lakehouse-tables).
- Google Cloud. [Use Binary Deletion Vectors in Iceberg V3 tables](https://docs.cloud.google.com/lakehouse/docs/use-iceberg-v3-binary-deletion-vectors).
- Google Cloud. [Use the geography data type in Iceberg V3 tables](https://docs.cloud.google.com/lakehouse/docs/use-iceberg-v3-geography-datatype).
- Google Cloud. [Configure table options](https://docs.cloud.google.com/lakehouse/docs/table-options).
- Google Cloud. [Upgrade Iceberg V1 tables to V2](https://docs.cloud.google.com/lakehouse/docs/update-tables).
- Google Cloud. [Use the Apache Iceberg REST catalog endpoint](https://docs.cloud.google.com/lakehouse/docs/lakehouse-iceberg-rest-catalog).
- Google Cloud. [Interact with borderless Lakehouse data in BigQuery](https://docs.cloud.google.com/bigquery/docs/lakehouse-in-bigquery) (Iceberg table capabilities comparison, row-level and column-level security).
