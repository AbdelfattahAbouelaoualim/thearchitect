---
title: "Graph Databases at the End of 2026: GQL, SQL/PGQ and the Graph Layer Over Your Tables"
layout: post
date: 2026-11-27
description: "Where the ISO GQL and SQL/PGQ standards stand, how BigQuery, Spanner, PostgreSQL, Oracle and Neo4j implement them, and when a graph layer over existing tables is enough."
image: "graph_theory.jpg"
cover: "covers/graph-databases-gql-2026.svg"
categories: ["Database Technology", "Graph Databases"]
---

For most of the last fifteen years, choosing a graph database also meant choosing a query language: Cypher for Neo4j, Gremlin for TinkerPop-based systems, SPARQL for RDF stores, plus several proprietary dialects. That changed with two ISO standards. SQL/PGQ (2023) added property graph queries to SQL, and GQL (2024) defined a standalone graph query language. By the end of 2026, the major vendors have chosen sides, and a new option has become mainstream: a graph defined as a logical layer over tables you already have, queried inside the warehouse or the relational database.

This post covers what the two standards contain, how BigQuery, Spanner, PostgreSQL, Oracle, Neo4j and a few others implement them as of late November 2026, how graphs are used for retrieval with large language models (GraphRAG), and a decision guide: when a graph layer over existing tables is enough, and when a native graph database is still the better tool.

All sources are public documentation, release notes, standards catalogue pages and papers, linked at the end. The code examples follow the syntax shown in the official docs; they are illustrative and were not run on a live system. I did not benchmark any of the products.

## 1. Two standards, one pattern language

A **property graph** is a set of nodes (also called vertices) and edges. Each node and edge can carry one or more labels (such as `Person` or `Transfers`) and a set of key-value properties. Edges are directed and connect a source node to a destination node.

ISO published two standards for this model:

| Standard | Published | What it is |
|---|---|---|
| ISO/IEC 9075-16:2023, *SQL/PGQ* | June 2023 | Part 16 of SQL:2023. Lets you declare a property graph over existing tables and query it from SQL with the `GRAPH_TABLE` operator. |
| ISO/IEC 39075:2024, *GQL* | 12 April 2024 | A standalone database language (610 pages) for defining, querying and modifying property graphs. |

The ISO catalogue lists a corrigendum for SQL/PGQ (Cor 1:2026) and marks a new draft of part 16 as under development. Both standards come from the same committee (ISO/IEC JTC 1/SC 32), and they share the same **graph pattern** sub-language. A pattern such as `(a:Account)-[t:Transfers]->(b:Account)` means the same thing in both. The difference is the surrounding shell:

- In **SQL/PGQ**, a pattern lives inside `GRAPH_TABLE(...)` in a SQL `FROM` clause and returns rows. Everything else (joins, aggregation, window functions) is ordinary SQL.
- In **GQL**, the graph query is the whole statement: `MATCH`, then filters, then `RETURN`. GQL also covers sessions, transactions, graph types and data modification.

Two pattern features matter most in practice. **Quantified path patterns** express variable-length traversals, for example "one to three transfers away", written `->{1,3}`. **Path search prefixes** such as `ANY SHORTEST` select among the matching paths. These are where graph queries stop being simple joins.

## 2. Graph inside the warehouse: BigQuery Graph

BigQuery Graph lets you declare a property graph over existing BigQuery tables or views. The documentation describes the graph as a logical layer: no data is copied, and the graph respects the underlying tables' column-level security, data masking and row-level security. Google describes its query language as "compatible with the ISO GQL standard and the ISO Property Graph Queries (SQL/PGQ) standard".

**Status as of late November 2026.** The release notes record these steps:

- **31 August 2026:** "BigQuery Graph is generally available (GA)", along with the `CALL` graph query statement and the `IS_ACYCLIC`, `IS_SIMPLE` and `IS_TRAIL` path functions.
- **1 October 2026:** chatting with graphs in conversational analytics became GA.
- **6 November 2026:** "You can now use BigQuery Graph and run Graph Query Language (GQL) queries when you use on-demand pricing."
- **10 November 2026:** graph measures, which lock an aggregation to a key to avoid overcounting, became GA.

Pricing needs care. On 20 and 27 August 2026, Google announced that from 26 April 2027, core graph processing would be restricted to Enterprise and Enterprise Plus edition reservations, deprecating Standard edition and on-demand billing for it. The 6 November entry then added on-demand support without referring back to that notice. The current overview page says GQL queries need "on-demand pricing or a reservation on the Enterprise or Enterprise Plus edition". My reading is that on-demand works today, Standard edition does not, and the earlier deprecation date has not been explicitly withdrawn on the release notes page. Check the pricing page before committing to on-demand graph workloads beyond April 2027.

A graph is declared with DDL. This example follows the one in the BigQuery documentation:

```sql
CREATE OR REPLACE PROPERTY GRAPH graph_db.FinGraph
  NODE TABLES (
    graph_db.Account,
    graph_db.Person
  )
  EDGE TABLES (
    graph_db.PersonOwnAccount
      SOURCE KEY (id) REFERENCES Person (id)
      DESTINATION KEY (account_id) REFERENCES Account (id)
      LABEL Owns,
    graph_db.AccountTransferAccount
      SOURCE KEY (id) REFERENCES Account (id)
      DESTINATION KEY (to_id) REFERENCES Account (id)
      LABEL Transfers
  );
```

And queried in GQL:

```sql
GRAPH graph_db.FinGraph
MATCH
  (person:Person {name: "Dana"})-[own:Owns]->
  (account:Account)-[transfer:Transfers]->(account2:Account)<-[own2:Owns]-(person2:Person)
RETURN
  person.name AS owner,
  transfer.amount AS amount,
  person2.name AS transferred_to
ORDER BY person2.name;
```

The same graph can be queried from SQL with `GRAPH_TABLE`, which is how you mix graph patterns with joins and aggregations:

```sql
SELECT name, id
FROM GRAPH_TABLE(
  graph_db.FinGraph
  MATCH (n:Person)
  RETURN n.name AS name, n.id AS id
);
```

Two caveats from the docs are worth knowing. First, BigQuery does not stop you from changing a table that a graph depends on; if you change it without updating the graph, graph queries can break. Second, the overview positions BigQuery Graph for analytical workloads and points to Spanner Graph for "real-time operations, millisecond latency, or k-hop queries from a single node".

## 3. Graph inside the operational database: Spanner Graph

Spanner Graph applies the same idea to Spanner, Google's globally distributed relational database. Google announced it as generally available on 31 January 2025. It offers an "ISO Graph Query Language (GQL)-compatible graph query interface", interoperability between GQL and SQL, and integrated vector and full-text search. It requires the Spanner Enterprise or Enterprise Plus edition, and it does not support Spanner's PostgreSQL interface: graphs are a GoogleSQL-dialect feature.

The 2025-2026 release notes show steady additions: the `ANY CHEAPEST` path search prefix (December 2025), graphs built on SQL views (January 2026), factorized execution hints for traversals (May 2026), built-in graph algorithms in Preview (May 2026), schemaless dynamic properties without explicit casts (October 2026), and natural-language-to-GQL generation in Preview (November 2026).

The pattern syntax from the Spanner reference shows both quantifiers and path search prefixes:

```sql
GRAPH FinGraph
MATCH ANY SHORTEST (a:Account {is_blocked: true})-[t:Transfers]->{1, 4} (b:Account)
RETURN a.id AS src, b.id AS dst;
```

The GA announcement also showed a path variable with a path function:

```sql
GRAPH FinGraph
MATCH p = (:Account)-[:Transfers]->{2,5}(:Account)
RETURN IS_ACYCLIC(p) AS is_acyclic_path, TO_JSON(p) AS full_path;
```

The BigQuery Graph overview makes the split between the two Google products explicit: Spanner Graph for transactional, low-latency traversals; BigQuery Graph for large analytical scans. Both use the same GoogleSQL graph syntax, so queries move between them with few changes.

## 4. PostgreSQL and Oracle: SQL/PGQ in the relational database

**PostgreSQL.** On 16 March 2026, Peter Eisentraut committed an implementation of SQL/PGQ to PostgreSQL's development branch. The commit message describes it as "according to SQL/PGQ standard (ISO/IEC 9075-16:2023)" and lists the `GRAPH_TABLE` table function and `CREATE/ALTER/DROP PROPERTY GRAPH`. On 7 September 2026, a commit titled "Revert SQL Property Graph Queries (SQL/PGQ)" removed it from the `REL_19_STABLE` branch. PostgreSQL 19 was released on 19 November 2026, and its release notes do not mention property graphs. Neon's PostgreSQL 19 guide says the earliest return would be PostgreSQL 20; that is a third-party expectation, not a project commitment. The revert commit links to a mailing-list discussion; I did not find a reason stated in the commit itself, so I will not guess at one.

For reference, this is the syntax the PostgreSQL 19 beta used, as documented by Neon. It is close to the standard and to the BigQuery and Spanner forms:

```sql
CREATE PROPERTY GRAPH social_graph
  VERTEX TABLES (
    users LABEL person PROPERTIES (id, name)
  )
  EDGE TABLES (
    follows
      SOURCE KEY (follower_id) REFERENCES users (id)
      DESTINATION KEY (followed_id) REFERENCES users (id)
      LABEL follows
  );

SELECT * FROM GRAPH_TABLE (social_graph
    MATCH (a IS person WHERE a.name = 'Alice')-[IS follows]->(b IS person)
    COLUMNS (b.name AS followed_name)
);
```

Note the standard SQL/PGQ form: `IS` for labels and a `COLUMNS` clause for output, where GoogleSQL accepts GQL-style `:` labels and `RETURN`.

Until then, the main graph option on PostgreSQL is **Apache AGE**, an extension that adds Cypher queries over graph data stored in PostgreSQL. Its release notes list version 1.7.0 (21 January 2026) with PostgreSQL 18 support.

**Oracle.** Oracle Database 23ai supports SQL property graphs and `GRAPH_TABLE`. Oracle's SQL Language Reference has a compliance appendix listing SQL/PGQ feature codes. Most are supported. A few are covered by Oracle-specific equivalents, for example `VERTEX_ID` and `EDGE_ID` instead of the standard `ELEMENT_ID` function. A few are partial, such as the all-properties reference, which is supported only in the `COLUMNS` clause.

## 5. Dedicated graph databases: Neo4j and others

Neo4j has said it "will not offer a separate alternative query language to Cypher, but will make Cypher a GQL-compliant implementation". Several GQL features already exist in Cypher, such as quantified path patterns since Neo4j 5.9 and `INSERT` as a synonym for `CREATE` since 5.18.

Neo4j now versions the language separately from the server. **Cypher 25** was introduced with Neo4j 2025.06 as a clone of Cypher 5 plus new features; Cypher 5 is frozen. The GQL conformance appendix (updated for Neo4j 2026.06) states that "Cypher supports the majority of mandatory GQL features". The mandatory features listed as unsupported are:

- session management (`SESSION SET`, `SESSION RESET`, `SESSION CLOSE`), handled by the driver session API;
- transaction management (`START TRANSACTION`, `COMMIT`, `ROLLBACK`), handled by the driver transaction API;
- graph expressions (`CURRENT_GRAPH`, `CURRENT_PROPERTY_GRAPH`);
- schema references (`AT`, `HOME_SCHEMA`, `CURRENT_SCHEMA`);
- the GQL reserved-word list, which differs from Cypher's.

In practice, the query body (patterns, filtering, returning) is where Cypher and GQL already agree most; the gaps are in the session and catalogue layer. A traversal written for Neo4j looks almost identical to the GoogleSQL version:

```cypher
MATCH (src:Account {id: 7})-[:Transfers]->{1,3}(dst:Account)
RETURN DISTINCT dst.id
```

On the retrieval side, Neo4j's vector index docs state that "as of Neo4j 2026.01, the preferred way of querying vector indexes is by using the Cypher SEARCH clause", and the older `db.index.vector.queryNodes` procedures are deprecated as of 2026.04.

Not every dedicated engine has moved to GQL. Amazon Neptune's documentation lists Gremlin and openCypher for property graphs and SPARQL for RDF; it does not list GQL. I did not survey the many other graph engines, so this section is not exhaustive.

## 6. GraphRAG: graphs as retrieval context for LLMs

**Retrieval-augmented generation (RAG)** feeds an LLM with passages retrieved for a question, usually by vector similarity. It works well when the answer sits in a few passages. It works less well for questions that need structure ("which suppliers are two steps from this sanctioned entity?") or a view of a whole corpus.

The term **GraphRAG** covers two related ideas:

1. **LLM-built knowledge graphs.** Microsoft Research's paper *From Local to Global: A Graph RAG Approach to Query-Focused Summarization* (Edge et al., 2024) uses an LLM to "derive an entity knowledge graph from the source documents", then "pregenerate community summaries for all groups of closely related entities". At query time each community summary produces a partial answer, and these are combined. The authors report substantial gains over a conventional RAG baseline in comprehensiveness and diversity of answers on "global sensemaking" questions over datasets of around one million tokens.
2. **Vector search plus graph traversal.** Vector or keyword search finds entry points, then a graph query expands to related entities and their properties. The expanded neighbourhood becomes the LLM's context.

The second pattern is what the databases above support directly. Spanner Graph's GA post describes GraphRAG as combining "graph queries with vector search to provide a richer context to the LLM", with a LangChain integration. BigQuery's graph search tutorial generates embeddings with `AI.EMBED` in a generated column, uses `AI.SEARCH` to find similar `Account` nodes, stores their IDs, and then filters a `GRAPH ... MATCH` query with `WHERE a.id IN UNNEST(similar_account)`. Neo4j does the same within Cypher using vector indexes and the `SEARCH` clause.

GraphRAG is not free. Building an entity graph with an LLM costs tokens at indexing time, and extraction quality limits answer quality. If your data already has explicit relationships in tables (accounts, transfers, ownership), you can skip extraction and declare the graph over those tables.

## 7. Decision guide: graph layer or native graph database?

The key change of 2025-2026 is that "we need graph queries" no longer implies "we need a graph database". The question is where the data lives, how fresh it must be, and what kind of traversal you run.

### A graph layer over existing tables is usually enough when

- The entities and relationships already exist as tables in your warehouse or relational database, and you want to avoid a second copy and a sync pipeline.
- Queries are analytical: fraud rings over a month of transfers, supply-chain exposure, lineage, bounded k-hop expansions that end in aggregations.
- Governance matters: the graph inherits table-level security and masking (documented for BigQuery Graph), and data stays in one place.
- Your team knows SQL. `GRAPH_TABLE` lets you add one pattern to an existing query instead of moving the whole workload.
- For operational, low-latency traversals on Google Cloud, Spanner Graph covers the same pattern on transactional data.

### A native graph database is still worth considering when

- The workload is many short, deep, unbounded traversals from single starting points at low latency, and the graph is the primary data model rather than a view over relational tables.
- The schema is fluid and relationship-heavy, and you would otherwise create join tables for every new relationship type.
- You rely on a mature graph ecosystem: graph algorithms libraries, visual exploration tools, Cypher-specific features and drivers.
- You need features outside the standards that your relational engine lacks.

### Adoption checklist

1. **Model first.** Decide which tables are nodes and which are edges, and make sure every edge table has clean source and destination keys.
2. **Check the status of each feature you need.** "GA" for the product does not mean GA for every function. In Spanner Graph, built-in algorithms and natural-language-to-GQL generation are still Preview as of late November 2026.
3. **Check pricing and editions.** Spanner Graph needs Enterprise or Enterprise Plus. BigQuery Graph needs on-demand or Enterprise/Enterprise Plus, with the April 2027 notice above still on record.
4. **Write portable patterns.** Keep the `MATCH` part close to the shared GQL/SQL-PGQ pattern syntax, and isolate vendor functions. This is the part most likely to carry over between products.
5. **Protect the graph definition.** Since BigQuery does not block schema changes to underlying tables, add a test that runs a cheap graph query after migrations.
6. **Measure on your data.** Variable-length paths can grow fast. Bound quantifiers (`{1,4}`, not unbounded) and test with realistic fan-out.

### Open questions and limits

- **Portability is partial.** GoogleSQL, Oracle and the PostgreSQL beta all accept the core pattern syntax, but they differ in details (`:` versus `IS` labels, `RETURN` versus `COLUMNS`, vendor ID functions). I have not seen an independent conformance test suite that compares implementations.
- **PostgreSQL's timeline is unclear.** Native SQL/PGQ did not ship in PostgreSQL 19; any return date is speculation until it is committed again.
- **No neutral benchmarks.** I found no independent, recent comparison of graph-over-tables engines against native graph databases on the same workload, and I did not run one.

## Sources

- [BigQuery Graph overview (Google Cloud docs)](https://docs.cloud.google.com/bigquery/docs/graph-overview)
- [Create and query a graph in BigQuery (Google Cloud docs)](https://docs.cloud.google.com/bigquery/docs/graph-create)
- [BigQuery GRAPH_TABLE operator reference (Google Cloud docs)](https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/graph-sql-queries)
- [Search a graph in BigQuery (Google Cloud docs)](https://docs.cloud.google.com/bigquery/docs/graph-search)
- [BigQuery release notes (Google Cloud docs)](https://docs.cloud.google.com/bigquery/docs/release-notes)
- [Spanner Graph overview (Google Cloud docs)](https://docs.cloud.google.com/spanner/docs/graph/overview)
- [Spanner graph patterns reference (Google Cloud docs)](https://docs.cloud.google.com/spanner/docs/reference/standard-sql/graph-patterns)
- [Spanner GRAPH_TABLE reference (Google Cloud docs)](https://docs.cloud.google.com/spanner/docs/reference/standard-sql/graph-sql-queries)
- [Spanner release notes (Google Cloud docs)](https://docs.cloud.google.com/spanner/docs/release-notes)
- [Spanner Graph is now GA (Google Cloud blog, 31 January 2025)](https://cloud.google.com/blog/products/databases/spanner-graph-is-now-ga)
- [ISO/IEC 39075:2024 GQL (IEC webstore)](https://webstore.iec.ch/en/publication/94107)
- [ISO/IEC 9075-16:2023 SQL/PGQ (ISO catalogue)](https://committee.iso.org/es/sites/isoorg/contents/data/standard/07/94/79473.html?browse=ics)
- [PostgreSQL commit: SQL Property Graph Queries (SQL/PGQ), 16 March 2026](https://www.postgresql.org/message-id/E1w247I-0000Tk-2Y%40gemulon.postgresql.org)
- [PostgreSQL commit: Revert SQL/PGQ on REL_19_STABLE, 7 September 2026](https://www.postgresql.org/message-id/E1x3f62-00000003sxF-0zQO@gemulon.postgresql.org)
- [PostgreSQL 19 release notes](https://www.postgresql.org/docs/19/release-19.html)
- [SQL/PGQ in PostgreSQL 19 (Neon guide)](https://neon.com/postgresql/postgresql-19/sql-pgq-graph-queries)
- [Apache AGE release notes](https://age.apache.org/release-notes)
- [Oracle compliance with SQL/PGQ (Oracle Database 23ai SQL Language Reference)](https://docs.oracle.com/en/database/oracle/oracle-database/23/sqlrf/oracle-compliance-sql-pgq.html)
- [Neo4j Cypher manual: GQL conformance](https://neo4j.com/docs/cypher-manual/current/appendix/gql-conformance/)
- [Neo4j Cypher manual: currently unsupported mandatory GQL features](https://neo4j.com/docs/cypher-manual/current/appendix/gql-conformance/unsupported-mandatory/)
- [Neo4j Cypher manual: selecting Cypher 5 or Cypher 25](https://neo4j.com/docs/cypher-manual/current/queries/select-version/)
- [Neo4j Cypher manual: vector indexes](https://neo4j.com/docs/cypher-manual/current/indexes/semantic-indexes/vector-indexes/)
- [GQL is here: Your Cypher queries in a GQL world (Neo4j blog)](https://neo4j.com/blog/cypher-gql-world/)
- [What is Amazon Neptune? (AWS docs)](https://docs.aws.amazon.com/neptune/latest/userguide/intro.html)
- [Edge et al., From Local to Global: A Graph RAG Approach to Query-Focused Summarization (arXiv 2404.16130)](https://arxiv.org/abs/2404.16130)
