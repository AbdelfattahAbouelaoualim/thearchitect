---
title: "BigQuery AI Functions in SQL: AI.IF, AI.CLASSIFY, AI.AGG and Friends at the End of 2026"
layout: post
date: 2026-11-19
description: "What BigQuery's SQL AI functions do as of late November 2026, which are GA, how authentication, quotas and optimized mode work, and the design patterns that keep cost and quality under control."
image: "bigquery-gcp-advanced.jpg"
cover: "covers/bigquery-ai-functions-sql.svg"
categories: ["Data Engineering", "Cloud Computing", "GCP"]
---

BigQuery now lets you call a large language model from a `WHERE` clause. `AI.IF` filters rows on a condition written in plain English, `AI.CLASSIFY` assigns labels, `AI.SCORE` ranks, and `AI.AGG` summarises a whole group of rows the way `STRING_AGG` concatenates them. Around these "managed" functions, Google has added document chunking, translation and a statistical root-cause function, all callable from GoogleSQL. During 2026 most of them moved from Preview to general availability (GA), but the path was not linear: two functions were temporarily disabled during Preview, and blog posts written at different moments disagree on what is GA.

This post sorts that out. It covers what each function does, its status as of late November 2026 with the date taken from the official release notes, how authentication works (your own credentials or a connection), how quotas and costs are controlled, and the pitfalls and design patterns that matter once you run these functions on millions of rows.

All sources are public Google Cloud documentation and release notes, plus one Google Cloud blog post, linked at the end. I did not run any of these functions for this post: the SQL examples follow the syntax in the official reference pages and are illustrative, not tested on a live system.

## 1. Two families of AI functions

The BigQuery generative AI overview splits the functions into two groups.

- **General-purpose functions** (`AI.GENERATE`, `AI.GENERATE_TABLE`, `AI.GENERATE_TEXT` and the embedding functions) give you, in the documentation's words, "full control and transparency on the choice of model, prompt, and parameters". Their output includes a status and the full model response. `AI.GENERATE` and `AI.GENERATE_TABLE` were announced GA on November 18, 2025.
- **Managed functions** (`AI.IF`, `AI.SCORE`, `AI.CLASSIFY`, `AI.AGG`) have a smaller syntax. BigQuery "uses prompt engineering and can select the appropriate model and parameters", and the function returns a plain scalar (`BOOL`, `FLOAT64`, `STRING`) without a status column.

Managed functions trade control for convenience: you describe the intent and BigQuery chooses the model and prompt wrapper. General-purpose functions make you own the prompt and parsing, and give per-row diagnostics in return.

Three other functions covered here are not Gemini calls: `AI.CHUNK_DOCUMENT` uses Document AI, `AI.TRANSLATE` the Cloud Translation API, and `AI.KEY_DRIVERS` is statistical.

## 2. Status as of late November 2026

The table below comes from the BigQuery release notes. Where third-party articles give different dates, the release notes win.

| Function / feature | First Preview | GA | Notes |
|---|---|---|---|
| `AI.IF`, `AI.SCORE`, `AI.CLASSIFY` | Oct 27, 2025 | **Apr 13, 2026** | End-user credentials support added Jan 22, 2026; `endpoint` argument added Jan 23, 2026 |
| `AI.CLASSIFY` multiple categories | Feb 12, 2026 | Listed in the Nov 17, 2026 GA note | `output_mode => 'multi'` |
| Optimized mode (`AI.IF`, `AI.CLASSIFY`) | Apr 13, 2026 | **Nov 17, 2026** | Requires embeddings |
| `AI.AGG` | Apr 6, 2026 | **Oct 13, 2026** | Preview disabled Apr 13, re-announced May 20; `output_schema` GA Oct 14, 2026 |
| `AI.KEY_DRIVERS` | Apr 16, 2026 | **Sep 29, 2026** | Preview disabled May 14, restored Jun 11 |
| `AI.CHUNK_DOCUMENT` | not found | **Oct 21, 2026** | Table-valued function |
| `AI.TRANSLATE` | not found | **Oct 22, 2026** | NMT and Translation LLM |
| Google Drive `ObjectRef` in AI functions | Dec 1, 2026 | Preview | Requires allowlisting |

"Not found" means no Preview entry appears in the release notes. The commonly reported dates (April 2026 for the three managed functions, September 2026 for `AI.KEY_DRIVERS`) match the release notes.

## 3. The managed functions

### 3.1 AI.IF: a natural-language predicate

`AI.IF` returns a `BOOL`, so it can sit in a `WHERE` clause or a join condition. The prompt is either a `STRING` or a `STRUCT` that mixes text and `ObjectRef` values (references to images, audio, video or documents in Cloud Storage); BigQuery concatenates the struct fields in order. Optional arguments include `examples` (sample inputs with their expected `BOOL`, the reference recommends at most five), `connection_id`, `endpoint`, `embeddings`, `optimization_mode` and `max_error_ratio`.

```sql
-- Illustrative, not run.
SELECT ticket_id, ticket_text
FROM support.tickets
WHERE AI.IF(('This ticket reports a billing problem: ', ticket_text));
```

### 3.2 AI.SCORE: ranking

`AI.SCORE` returns a `FLOAT64` and is typically used with `ORDER BY`. The reference states that BigQuery rewrites your prompt to generate a scoring rubric, and that "there is no fixed default range for the score". It recommends putting the scale in the prompt. The documented example looks like this:

```sql
SELECT
  feedback,
  AI.SCORE(('On a scale from 1 to 10, rate how urgent this feedback is: ', feedback)) AS score
FROM mydataset.customer_feedback
ORDER BY score DESC LIMIT 5;
```

A practical consequence: scores are relative to the rubric BigQuery generated for that prompt. Comparing scores across different prompts, or across runs where the selected model may differ, is not meaningful unless you pin the model (section 4) and keep the prompt fixed.

### 3.3 AI.CLASSIFY: labels from a closed list

`AI.CLASSIFY` takes the input and a `categories` array, either plain labels or `(label, description)` pairs. It returns a `STRING` by default. With `output_mode => 'multi'` it returns an `ARRAY<STRING>` of zero or more labels. The reference suggests adding an `'Other'` category for inputs that fit nothing.

```sql
-- Illustrative, not run.
SELECT
  ticket_id,
  AI.CLASSIFY(
    ticket_text,
    categories => ['Login issue', 'Payment problem', 'Feature request', 'Other']
  ) AS ticket_type
FROM mydataset.support_tickets;
```

### 3.4 AI.AGG: an aggregate over meaning

`AI.AGG(input, instruction)` is an aggregate function: with `GROUP BY` it returns one value per group. Inputs can be text, or `ObjectRef` values for images, audio, video and PDF. Since October 14, 2026 (GA), an `output_schema` string such as `'topic STRING NOT NULL, mentions INT64'` makes it return a `STRUCT` instead of free text; the reference advises `NOT NULL` on most fields because the model might otherwise return `NULL`.

To handle groups larger than a model context window, `AI.AGG` batches the rows and aggregates the batch results over several levels. Two consequences are documented: the total tokens sent to Gemini exceed the token count of the source data, and output is capped at 10,000 tokens per group. The reference recommends no more than 1,000 distinct groups and gives row guidance per modality (up to 20 million rows for text, 100,000 for PDF, 10,000 for audio, 1,000 for video). Unlike the scalar functions, when some model calls fail `AI.AGG` returns partial results rather than `NULL` rows.

## 4. Model selection and where data is processed

If you omit `endpoint`, BigQuery picks a model per query "based on the query", aiming for a balance of cost and quality. The reference lists the supported models (Gemini 4 and Gemini 3.x Flash variants as of this writing). Short model names resolve to the `us`, `eu` or `global` endpoint depending on the query's region; `asia-south1` requires the fully qualified global endpoint.

- **Reproducibility.** Automatic model selection is convenient for exploration. For a pipeline whose outputs feed reports or downstream joins, pin `endpoint` so that a change of underlying model is a deliberate change in your code, not a silent one.
- **Data residency.** The reference states that the global endpoint is not suitable if you have data processing location requirements. If residency matters, use a regional (`us` or `eu`) endpoint explicitly.

## 5. End-user credentials or a connection

Calling Gemini from BigQuery originally required a Cloud resource **connection**: a BigQuery object backed by a Google-managed service account, which you grant access to Vertex AI. The November 18, 2025 release notes added **end-user credentials (EUC)** to the general-purpose functions, and since January 22, 2026 `AI.IF`, `AI.SCORE` and `AI.CLASSIFY` support them too: if you omit `connection_id`, the query runs with the caller's Google Account. The reference pages for `AI.AGG`, `AI.CHUNK_DOCUMENT` and `AI.TRANSLATE` document the same default.

The permissions guide says that "in most cases" you can use your own credentials and leave the connection out. The caller then needs two roles on the project:

```sql
GRANT `roles/aiplatform.user`, `roles/bigquery.jobUser`
ON PROJECT `PROJECT_ID`
TO "USER_OR_GROUP";
```

It also gives one explicit reason to use a connection: "If your query job is expected to run for 48 hours or longer, you should use a BigQuery connection." The connection's service account needs `roles/aiplatform.user`, and connections can be created in SQL (`CREATE CONNECTION ... OPTIONS (connection_type = "CLOUD_RESOURCE")`, DDL that became GA on April 2, 2026).

The guide says nothing specific about scheduled queries or orchestrated pipelines. My reading, which is an architectural opinion rather than documented guidance: EUC is a good default for interactive analysis, because access follows the person and per-user token quotas (section 6) apply naturally. For production pipelines, a connection or a dedicated service account gives a stable identity that does not depend on one employee's account and permissions.

## 6. Quotas and cost control

### 6.1 Throughput quotas

For `AI.IF`, `AI.SCORE` and `AI.CLASSIFY` on Gemini 3 and later, the quotas page sets no fixed requests-per-minute limit: throughput comes from **dynamic shared quota (DSQ)**, a shared pool allocated by real-time availability and demand. The documented limit is 10,000,000 rows per job (assuming about 500 input and 50 output tokens per row). For `AI.AGG` it is 20,000,000 rows per job. Provisioned Throughput, a fixed-term subscription, is the option for reserved capacity.

### 6.2 Token quotas

Google announced token-based cost management as GA in a blog post dated October 15, 2026. Four daily quotas apply globally across regions and reset at midnight Pacific time:

| Quota | Default |
|---|---|
| Input tokens per day, per project (`GenAiInputTokensPerDay`) | 200,000,000,000 |
| Input tokens per day, per user | 150,000,000,000 |
| Output tokens per day, per project (includes thought tokens) | 20,000,000,000 |
| Output tokens per day, per user | 15,000,000,000 |

They cover inference functions that call Gemini, not embedding or semantic search functions such as `AI.EMBED`. Enforcement works in two steps: a query is rejected up front with `QuotaExceeded` only if a quota it needs is already exhausted; otherwise it starts, and if a quota runs out mid-query, BigQuery stops sending new LLM calls. For managed functions, `max_error_ratio` then decides between partial results and a failed query. Quotas can be set in the console, with `gcloud quotas preferences update`, or with the Terraform resource `google_cloud_quotas_quota_preference`.

The blog post recommends starting with per-user quotas, using `AI.COUNT_TOKENS` to size inputs (noting that its count is "a lower bound on input tokens"), and keeping a Cloud Billing spend cap as a project-wide safety net.

### 6.3 Tracking spend

Each call is billed as Gemini usage on top of BigQuery compute. The overview explains how to find a job's model charges in Cloud Billing reports by filtering on the label `bigquery_job_id_prefix`, and notes some charges can take up to 24 hours to appear. The Job information pane shows input, output, thought and cached token counts per query. I did not find a per-token price on the function pages, so this post quotes none.

## 7. Optimized mode: distillation inside the query

Optimized mode (GA since November 17, 2026) applies to `AI.IF` and `AI.CLASSIFY` only. The mechanism, per the documentation:

1. BigQuery samples a representative set of rows and has Gemini label them.
2. It trains a lightweight local model on those labels, using your embeddings as features.
3. It checks the local model's accuracy against the LLM. If the threshold is not met, the query fails by default with an explanation.
4. The local model handles most rows; rows with missing embeddings, and some rows kept for consistency, still go to the LLM.

Requirements: an `embeddings` argument (or autonomous embedding generation on the table), all embeddings from the same model, and roughly 3,000 rows. `MINIMIZE_COST` is the default when embeddings are provided; `MAXIMIZE_QUALITY` always calls the LLM. `max_error_ratio` is not supported with `MINIMIZE_COST`. The documented example:

```sql
SELECT
  title,
  body,
  AI.IF(
    ('The following news story is about technology companies: ', body),
    embeddings => AI.EMBED(body, endpoint => 'text-embedding-005', task_type => 'CLASSIFICATION').result,
    optimization_mode => 'MINIMIZE_COST'
  ) AS is_tech_company
FROM `bigquery-public-data.bbc_news.fulltext`;
```

The documentation describes the savings only qualitatively and gives no figures. It also lists the failure modes: classes with too few samples, overlapping or incomplete categories, and `AI.IF` filters that match almost all or almost no rows.

## 8. The other three functions

**`AI.CHUNK_DOCUMENT`** (GA October 21, 2026) is a table-valued function. It takes a Cloud Storage URI (wildcards allowed), an object table, or a subquery returning an `ObjectRef` column named `ref`, and splits documents along their structure (headings, sections, tables) using the Document AI layout parser. `chunk_size` is a target maximum in tokens, from 1 to 2,000, default 1,000. Output columns include `chunk_id`, `start_page`, `end_page`, `content` and a per-row `status`. Billing is per processed page at Document AI rates, plus BigQuery compute. It is the natural first step of a retrieval-augmented generation (RAG) pipeline.

**`AI.TRANSLATE`** (GA October 22, 2026) calls the Cloud Translation API: neural machine translation (`nmt`) by default, or `model => 'translation-llm'`. With `return_details => TRUE` it returns a struct with `result`, `status` and the raw response. Outside the `US` and `EU` multi-regions it uses a global endpoint with no guaranteed processing location. The reference does not state billing.

**`AI.KEY_DRIVERS`** (GA September 29, 2026) answers "which segments explain the change in this metric?" You give it a table, a summable metric, 1 to 12 dimension columns and a `BOOL` column separating an interest group from a reference group. It returns segments with their metric in each group, the difference, an "unexpected difference" relative to what other segments predict, and a support measure. The reference describes statistical calculations and does not mention an LLM; it is closer to a built-in contribution analysis than to generative AI.

## 9. Pitfalls

- **`NULL` is an error signal.** Managed scalar functions return `NULL` for a row when the model call fails (quota, unavailability). The default `max_error_ratio` is 1.0, meaning the query succeeds as long as at least one row succeeds. In a `WHERE AI.IF(...)` clause, a failed row silently drops out. Set `max_error_ratio` explicitly in pipelines.
- **`LIMIT` does not limit cost.** The overview notes that `LIMIT` applies after batch processing, so the share of `NULL` values in results can exceed `max_error_ratio`. The `AI.AGG` reference also warns that with `JOIN` or `ORDER BY ... LIMIT` the rows actually processed can differ from expectations and suggests materialising the input first.
- **Token counts are lower bounds.** Managed functions wrap your prompt, `AI.SCORE` generates a rubric, and `AI.AGG` sends more tokens than the source data. Budget with a margin.
- **Throughput is shared.** DSQ gives no reservation, so latency and partial-failure rates can vary between runs.
- **Evaluation is your job.** Nothing in the managed functions reports accuracy, except the distillation quality check in optimized mode. Before trusting a classifier on 10 million rows, label a few hundred rows by hand and measure agreement. Re-run that check whenever you change the prompt or the endpoint.

## 10. Practical guidance

### Design patterns

- **Filter first.** Apply cheap deterministic predicates (dates, keywords, `LENGTH`, joins) before any `AI.*` call, so the LLM sees only candidate rows. Put the AI predicate on a CTE or a materialised table of candidates rather than relying on the optimiser's evaluation order.
- **Cache results in tables.** AI output is expensive and not guaranteed to be identical across runs. Write it to a table keyed by row ID, with the model endpoint, prompt version and timestamp, and process only new or changed rows on each run (a `MERGE` on a content hash works well).
- **Version prompts.** Treat prompts as code: keep them in your repository or in a small table, give each a version ID, and store that ID next to every result. Without it, you cannot tell which prompt produced a given label six months later.
- **Pin the endpoint in production** and use explicit regional endpoints when residency matters.
- **Materialise embeddings** if you plan to use optimized mode or semantic search.

### When to use, and when not

Use the managed functions to filter, classify or score free text and documents into a closed set of outputs, especially for SQL users who would otherwise export data to a notebook, and use optimized mode for large volumes with stable categories. Prefer `AI.GENERATE` or `AI.GENERATE_TABLE` when you need per-row diagnostics or a custom prompt; prefer a regular expression, lookup table or classic model when it does the job deterministically; and avoid uncached AI output where results must be reproducible for audit.

### Adoption checklist

1. Grant `roles/aiplatform.user` and `roles/bigquery.jobUser` to the right group; decide where connections are needed (long jobs, service identities).
2. Set per-user and per-project token quotas before opening access widely, plus a billing spend cap.
3. Build a labelled evaluation set and measure agreement before scaling.
4. Create result tables with prompt version, endpoint and timestamp columns.
5. Set `max_error_ratio` on every production query.

### Open questions

The function pages give no prices, optimized mode has no published savings figures, and DSQ makes throughput hard to predict. Google Drive `ObjectRef` support is still in Preview behind an allowlist as of late November 2026.

## Sources

- [BigQuery release notes](https://docs.cloud.google.com/bigquery/docs/release-notes)
- [The AI.IF function](https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-if)
- [The AI.SCORE function](https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-score)
- [The AI.CLASSIFY function](https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-classify)
- [The AI.AGG function](https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-agg)
- [The AI.CHUNK_DOCUMENT function](https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-chunk-document)
- [The AI.TRANSLATE function](https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-translate)
- [The AI.KEY_DRIVERS function](https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-key-drivers)
- [Generative AI overview](https://docs.cloud.google.com/bigquery/docs/generative-ai-overview)
- [Optimize AI function costs with model distillation](https://docs.cloud.google.com/bigquery/docs/optimize-ai-functions)
- [Set permissions for generative AI functions](https://docs.cloud.google.com/bigquery/docs/permissions-for-ai-functions)
- [Control costs with token quotas](https://docs.cloud.google.com/bigquery/docs/control-genai-costs)
- [BigQuery quotas and limits](https://docs.cloud.google.com/bigquery/quotas)
- T. Jaiswal, A. Williams. [Using BigQuery's generative AI cost management features](https://cloud.google.com/blog/products/data-analytics/using-bigquerys-generative-ai-cost-management-features). Google Cloud blog, October 15, 2026.
