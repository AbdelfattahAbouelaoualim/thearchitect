---
title: "Ontologies, Knowledge Graphs and AI at the End of 2026: What an Ontology Is, and How to Use One with LLMs and Agents"
layout: post
date: 2026-12-17
description: "Why ontologies returned with AI agents, what they are (TBox, ABox, open world), the W3C stack versus property graphs, GraphRAG, SHACL validation, semantic layers, and when not to build one."
image: "graph.jpg"
cover: "covers/ontologies-knowledge-graphs-ai.svg"
categories: ["Artificial Intelligence", "Graph Databases", "Data Architecture"]
---

For about fifteen years, "ontology" was a word most data teams avoided. It was associated with the Semantic Web, long modelling workshops and reasoners that few people ran in production. In 2026 the word is back in analyst notes, vendor roadmaps and research statements, for a practical reason: AI agents now query enterprise data on their own, and a language model that does not know what "customer", "active" or "supplier" mean in a given company guesses.

This post explains why the topic returned, what an ontology is and is not, how the two technical families (the W3C stack and labelled property graphs) compare, how language models use ontologies and help build them, and where I would place all this in an architecture, including the cases where an ontology is the wrong investment.

All sources are public and linked at the end. Standard statuses were checked on w3.org on 17 December 2026. Figures quoted from papers are the authors' figures on their own benchmarks; I did not reproduce any of them. The code examples are illustrative and were not run.

## 1. Why ontologies are back

An agent that answers a business question has to map words to data: which tables, which join path, which definition of a metric. A human analyst learns this from colleagues. An agent only has what is in its context window.

Forrester's post *Build Meaning Before Machines* (2 June 2026) puts it bluntly: "Data without meaning is unusable for autonomous systems", and of agents, "Without explicit context, they guess." Its advice is ordered: "The semantic layer is the right starting point" and "The knowledge graph is the long-term destination".

The academic view is more careful. A joint white paper from the Olympia AI Data Infrastructure Summit (Heraklion, 4 and 5 November 2026; arXiv 2611.41223, 21 authors from knowledge representation, data management and agent research) lists eleven principles. The fifth says that ontologies and knowledge graphs "provide stable identity, typed relations, temporal validity, provenance, constraint checking and auditable updates", and that they are "best treated as a reliability and structure layer inside hybrid memory architectures, not as a complete memory solution". Its economic test is one inequality: adopt an ontology-based approach when the gain in quality exceeds the cost to build and maintain it.

What changed is the consumer, not the logic: ontologies are now also read by models that are good with language and unreliable with unstated assumptions.

## 2. Precise definitions

### 2.1 Five terms that get blurred

The Olympia paper recalls the classic definition, ontologies as "explicit specifications of a shared conceptualisation", and gives a minimal formal one: an ontology is a triple O = (C, R, A) of classes, relations and **axioms** (logical statements that constrain how classes and relations may be interpreted), and a knowledge graph is a set of facts G over individuals such that O and G together are consistent. The axioms are what separate an ontology from its neighbours:

| Term | What it contains | What it does not give you |
|---|---|---|
| Taxonomy | Terms in a hierarchy (broader, narrower) | Relations other than hierarchy, formal semantics |
| Schema (relational, JSON, graph type) | The structure stored data must have | Meaning independent of one database; inference |
| Ontology | Classes, relations and axioms with formal semantics, independent of storage | The data itself |
| Knowledge graph | Facts about individuals as a graph, usually typed by a schema or ontology | Guaranteed formal semantics: many have only labels |
| Semantic layer | Metrics, dimensions and join paths mapped to physical tables | Class hierarchies, entity identity, inference |

A knowledge graph without an ontology is possible and common: Hogan et al.'s survey *Knowledge Graphs* treats schema, identity and context as separate layers on a graph data model.

### 2.2 TBox and ABox

Description logics, the family of logics behind OWL (the W3C Web Ontology Language), split a knowledge base in two. The **TBox** (terminological box) holds statements about classes and relations: "every Supplier is an Organization", "`supplies` links a Supplier to a Component". The **ABox** (assertional box) holds statements about individuals: "acme supplies valve42". In the notation above, the TBox is O and the ABox is G. The two parts change at different speeds and have different owners.

### 2.3 Open world, closed world

A relational database works under the **closed-world assumption**: a fact that is not stored is false. OWL works under the **open-world assumption**: a fact that is not stated is unknown. OWL also drops the unique name assumption: two identifiers may denote the same thing unless stated otherwise.

If the ontology says every supplier has exactly one country and the data gives none for acme, an OWL reasoner reports no error: the country exists and is unknown. If the data gives two, the reasoner may infer that the two country identifiers denote the same country. OWL axioms derive knowledge; they do not check data. Checking data is the job of **SHACL** (Shapes Constraint Language), which validates a graph as it stands against "shapes". Confusing the two is the most common mistake in discussions of ontologies for AI.

### 2.4 What a reasoner infers

A reasoner computes what follows from TBox plus ABox: whether the whole is consistent, which classes subsume which (classification), which classes an individual belongs to (realisation), and query answers that include inferred facts. With the two TBox statements above and the single fact "acme supplies valve42", it infers that acme is a Supplier (from the domain of `supplies`) and therefore an Organization.

## 3. Two technical families

### 3.1 The W3C stack

**RDF** (Resource Description Framework) represents everything as triples: subject, predicate, object, with global identifiers called IRIs. **RDFS** adds classes, subclass and subproperty relations, domains and ranges. **OWL 2** adds richer axioms: disjointness, cardinality, property characteristics such as transitivity. **SPARQL** is the query language, and SHACL the validation language.

OWL 2 DL, the variant interpreted with the Direct Semantics, corresponds to the description logic SROIQ. Reasoning over it is expensive, so the standard defines three profiles that trade expressiveness for guaranteed cost. Per the W3C documents: OWL 2 EL "enables polynomial time algorithms for all the standard reasoning tasks"; OWL 2 QL is designed so that data "stored in a standard relational database system can be queried through an ontology"; and for OWL 2 RL, reasoning "can be implemented using a standard Rule Language". QL is the basis of ontology-based data access, or virtual knowledge graphs: the ontology is mapped to tables (R2RML is the W3C mapping language) and SPARQL is rewritten to SQL, so no data is copied.

Status as of 17 December 2026, read from the W3C pages:

| Specification | Status | Date on the page |
|---|---|---|
| OWL 2 (overview, profiles) | Recommendation, work complete | 11 December 2012 |
| SHACL (1.0) | Recommendation | 20 July 2017 |
| RDF 1.2 Concepts and Abstract Data Model | Candidate Recommendation Draft | 16 November 2026 |
| RDF 1.2 Semantics | Candidate Recommendation track | 17 December 2026 |
| SPARQL 1.2 Query Language | Working Draft | 17 December 2026 |
| SHACL 1.2 Core | Working Draft | 17 December 2026 |

None of the 1.2 documents is a Recommendation yet; the stable references remain RDF 1.1, SPARQL 1.1 and SHACL 1.0. RDF 1.2 adds **triple terms**: a triple can appear as the object of another triple, linked by `rdf:reifies`, which gives a standard way to attach provenance, time or confidence to a statement (the Turtle 1.2 draft adds an annotation shorthand for it). SHACL 1.2 Core lists 34 changes from the 2017 version, including a `sh:reifierShape` constraint for such annotated statements, `sh:unit` for units and currencies, and `sh:agentInstruction`, defined as a way "to represent textual instructions that can be sent to a software agent". A validation language now has a field addressed to LLM agents. All of it can still change before Recommendation.

### 3.2 Labelled property graphs

A **labelled property graph** (LPG) has nodes and edges, each with labels and key-value properties. The languages are Cypher (with openCypher as its open specification), ISO GQL (ISO/IEC 39075:2024) and SQL/PGQ, which I covered in [the post on GQL and SQL/PGQ](/_posts/2026-12-11-graph-databases-gql-2026/). GQL can declare the structure of a property graph, but defines no model-theoretic semantics and no inference. An LPG is closed-world, like the relational databases it increasingly sits on.

### 3.3 An honest comparison

| Aspect | W3C stack (RDF, OWL, SHACL, SPARQL) | Labelled property graph (GQL, SQL/PGQ, Cypher) |
|---|---|---|
| Identity | Global IRIs, designed for merging sources | Local identifiers, per database |
| Schema | Optional; ontology is itself RDF data | Labels, optional graph types and constraints |
| Formal semantics | Yes (RDF Semantics, OWL 2 Direct Semantics) | No standard inference |
| World assumption | Open for OWL; SHACL validates the graph as given | Closed |
| Data on a relationship | Reification; triple terms once RDF 1.2 is final | Native edge properties |
| Typical strength | Integration across owners, shared vocabularies, validation | Traversal performance, developer familiarity, graph over existing tables |
| Typical cost | Steeper learning curve | Meaning lives in conventions and code |

Neither family is "more semantic" in daily use: many RDF graphs carry no axioms beyond class labels, and a disciplined LPG with documented labels can be easier for an agent to query than a sprawling OWL model.

### 3.4 What "ontology on a property graph" means

In practice, one of three things. First, a documented vocabulary of labels and relationship types, enforced by constraints or a graph type: a schema, with no inference. Second, an ontology imported as data into the property graph, with hierarchy edges that queries traverse explicitly; plugins exist for this (neosemantics, a Neo4j Labs project, lists import of OWL, SKOS and RDFS vocabularies, "Graph validation based on SHACL constraints" and "Basic inferencing"). Third, materialisation: run a reasoner outside, then load the inferred labels and edges. None gives open-world semantics, which is usually fine, provided nobody claims OWL behaviour the system does not have.

## 4. How LLMs use ontologies and graphs

### 4.1 Ontology-guided extraction

An LLM can turn text into triples. Without a target vocabulary it invents relation names, and the same relation appears under five spellings. Giving the model the classes, relations and their domains and ranges constrains the output and makes it checkable. Text2KGBench (Mihindukulasooriya et al., 2023) formalised this task, with seven metrics covering extraction quality, ontology conformance and hallucination. Its baselines were two 13-billion-parameter open models, so it defines the task; it is not evidence about current models.

### 4.2 GraphRAG and its variants

Retrieval-augmented generation (RAG) retrieves passages for a question and gives them to the model. Microsoft Research's GraphRAG paper (Edge et al., 2024) has an LLM extract an entity graph from the corpus and pre-compute summaries of communities of related entities; it targets questions about a whole corpus, where the authors note that "RAG fails on global questions".

Independent evaluation is more nuanced. *RAG vs. GraphRAG: A Systematic Evaluation and Key Insights* (Han et al., last revised 7 November 2026) compares both under one protocol. Plain RAG was stronger on single-hop questions; graph methods were stronger on multi-hop and temporal questions; in one of the tested setups (Llama 3.1-8B on MultiHop-RAG), a global community-summary variant scored 19.27 against RAG's 96.01 on questions whose correct answer is "no information", which points to a hallucination risk. It also shows position bias in LLM-as-judge comparisons: swapping the order of the two answers can flip the verdict. Note that these LLM-built graphs usually have no ontology: entity and relation types are whatever the extractor emitted.

### 4.3 Text-to-query constrained by an ontology

The most direct evidence for ontologies comes from question answering over enterprise SQL data. Sequeda, Allemang and Jacob (2023) built a benchmark on an insurance schema: GPT-4 zero-shot reached 16% accuracy generating SQL against the database, and 54% generating SPARQL against a knowledge graph view of the same data. Allemang and Sequeda (2024) then added an Ontology-Based Query Check: deterministic rules compare the generated SPARQL with the ontology (for example, a variable used as subject of a property must be compatible with that property's domain), and the explanation of each violation is sent back to the LLM for repair.

| Setup (same benchmark, GPT-4) | Accuracy | Error | "I don't know" |
|---|---|---|---|
| Text-to-SPARQL on the knowledge graph | 54.2% | 45.8% | n/a |
| With ontology check and LLM repair | 72.55% | 19.44% | 8% |

The limits travel with the numbers: one benchmark in one domain, checks covering a subset of RDFS, clauses such as `OPTIONAL`, `FILTER` and `UNION` excluded, and 60.62% accuracy on complex questions over the complex part of the schema. The design lesson holds regardless: an ontology gives a deterministic checker something to check, and "I don't know" is a better outcome than a wrong number.

### 4.4 Ontologies as tools for agents

An agent does not need the whole ontology in its prompt; it can fetch the relevant part through tools, the just-in-time retrieval pattern described in [the post on agent architecture](/_posts/2026-12-11-ai-agents-architecture-2026/). Metadata platforms now expose this through MCP (Model Context Protocol) servers. As one example of the category, the OpenMetadata MCP reference lists a knowledge graph group of tools: `ontology_describe` (return the ontology or one class or property), `sparql_query` (read-only), `entity_neighborhood` (multi-hop neighbourhood as RDF triples) and `shacl_validate`.

### 4.5 Validating LLM output with SHACL

A SHACL validation report is a structured list of violations: which node, which constraint, which value. That makes it good feedback for a model. A generate, validate, repair loop:

```python
# Illustrative pseudocode
def extract_validated(text, ontology, shapes, max_rounds=3):
    triples = llm_extract(text, vocabulary=ontology)
    for _ in range(max_rounds):
        report = shacl_validate(triples, shapes)
        if report.conforms:
            return triples
        triples = llm_repair(triples, violations=report.results)
    return quarantine(triples, report)   # never load unvalidated facts
```

How well LLMs repair is still being measured: Lin et al. (*A Formal Diagnostic Framework for Graph Repair Systems*, revised October 2026) inject violations with provable coverage of a schema's constraints and find that repair methods, LLM-based ones included, differ by constraint type. And conformance is not truth: a fact can satisfy every shape and be wrong.

### 4.6 Agent memory as a graph

Long-running agents need memory outside the context window, and a graph with timestamps is one way to store it. The Zep paper (Rasmussen et al., 2025), written by the authors of that system, describes a temporal knowledge graph and reports accuracy gains of up to 18.5% on the LongMemEval benchmark: the system authors' own figures and baselines. The Olympia statement gives the neutral framing: "agent memory is a decision problem over information, not merely a storage problem", and "logical consistency alone does not establish factual correctness".

## 5. How LLMs help build ontologies, and where that fails

Cost was always the objection to ontologies. LLMs change part of it.

**Drafting from requirements.** A **competency question** is a question the ontology must be able to answer ("which suppliers provide parts of this unit?"); a set of them is the ontology's requirements. Lippolis et al. (2025) tested LLMs on generating OWL drafts from user stories and competency questions (ten ontologies, 100 questions, 29 stories). Their best combination produced drafts they judged good enough for ontology engineers' requirements, which "significantly outperformed novice ontology engineers", while the models still made recurring errors and quality varied.

**Alignment.** Matching two ontologies (finding that `Client` here is `Customer` there) suits language models. Agent-OM (Qiang et al., first version 2023, revised in November 2026) reports results close to the long-standing best systems on simple matching tasks and significant improvements on complex and few-shot ones.

**Where it fails.** Zhang et al. (arXiv 2608.22974, of which I read only the abstract) name the trap: automatically built ontologies can look plausible while lacking the relational structure a decision needs. I would add three failure modes. Models write axioms as if the world were closed, using domain and range as constraints when they are inference rules. They over-model: fifty classes where ten are queried. And they cannot supply agreement: an ontology is a *shared* conceptualisation, and no model can decide for two departments what "active customer" means. LLMs reduce typing, not negotiation.

## 6. Semantic layers, metric standards and what an ontology adds

A metrics semantic layer defines measures, dimensions and joins once, so every tool computes "net revenue" the same way. The interchange standard here is **Apache Ossie** (incubating), which per its site "was previously known as Open Semantic Interchange (OSI)" and entered the Apache Incubator on 10 July 2026. Its core specification is a YAML format; the draft I read (`0.3.0.dev0`) has datasets, fields, relationships, metrics and an `ai_context` block with recommended keys `instructions`, `synonyms` and `examples`. Relationships are join conditions, and the spec is frank about their strength: "Cardinality is informational and does not imply referential integrity, join type, or filter propagation."

The project also has an ontology working group and a separate, unreleased ontology specification with concepts, an `extends` keyword for subtypes, relationships with multiplicities, mappings from datasets to concepts, and an optional `iri` pointing to "a class or property in an existing RDF or OWL vocabulary". The two worlds are meeting inside one project, though the ontology part is the less mature.

| Question | Metrics semantic layer | Ontology with a knowledge graph |
|---|---|---|
| "What is net revenue by region?" | Yes: this is its purpose | Poor fit: aggregation is not its strength |
| "Is a reseller a kind of customer?" | No class hierarchy | Yes: subclass axioms |
| "Are these two records the same supplier?" | No | Identity and `owl:sameAs`, with care |
| "Which suppliers are three steps upstream?" | No | Yes: path queries |

Forrester's ordering is sensible: start with the semantic layer, because metrics are where wrong answers are most visible and agreement is easiest to reach.

## 7. Architecture guidance

### 7.1 A reference architecture in prose

Source data stays where it is. A small ontology (TBox) is kept in version control and reviewed like code. Mappings connect it to the data, either virtually (queries rewritten to SQL, or a property graph declared over tables) or by materialising a graph. Facts extracted from documents by LLMs enter through a validation gate (section 4.5) and carry provenance. A metrics layer sits beside the ontology for aggregations. Agents reach all of it through a few tools: describe a concept, run a read-only query, validate. Every answer cites the query that produced it.

### 7.2 A minimal worked example

A small ontology in Turtle, with three facts:

```
@prefix ex:   <https://example.org/supply#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix owl:  <http://www.w3.org/2002/07/owl#> .
@prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .

# TBox
ex:Supplier  a owl:Class ; rdfs:subClassOf ex:Organization .
ex:Component a owl:Class .
ex:supplies  a owl:ObjectProperty ;
    rdfs:domain ex:Supplier ; rdfs:range ex:Component .
ex:partOf    a owl:ObjectProperty , owl:TransitiveProperty ;
    rdfs:domain ex:Component ; rdfs:range ex:Component .
ex:countryCode a owl:DatatypeProperty ; rdfs:range xsd:string .

# ABox
ex:acme    ex:supplies ex:valve42 .
ex:valve42 ex:partOf   ex:pump7 .
ex:pump7   ex:partOf   ex:coolingUnit1 .
```

A reasoner infers that `ex:acme` is a Supplier and that `ex:valve42` is part of `ex:coolingUnit1`. It does not complain that acme has no country. That rule belongs in a SHACL shape:

```
@prefix sh: <http://www.w3.org/ns/shacl#> .

ex:SupplierShape a sh:NodeShape ;
    sh:targetClass ex:Supplier ;
    sh:property [
        sh:path ex:countryCode ;
        sh:minCount 1 ; sh:maxCount 1 ;
        sh:pattern "^[A-Z][A-Z]$" ;
        sh:message "A supplier needs exactly one two-letter country code."
    ] .
```

One subtlety: SHACL targets nodes by the types present in the data graph. The type of `ex:acme` is only inferred, so the shape finds acme only if inference results are materialised before validation (or if the shape uses `sh:targetSubjectsOf ex:supplies`). "Infer, then validate" is an architecture decision.

A competency question, "which suppliers are upstream of cooling unit 1?", in SPARQL:

```
PREFIX ex: <https://example.org/supply#>

SELECT ?supplier ?component
WHERE {
  ?supplier  ex:supplies ?component .
  ?component ex:partOf+  ex:coolingUnit1 .
}
```

The `+` property path walks `partOf` one or more times, so no reasoner is needed. The same idea on a property graph, in Cypher with a GQL-style quantified path:

```cypher
MATCH (s:Supplier)-[:SUPPLIES]->(c:Component)
      -[:PART_OF]->{1,8}(u:Component {id: 'coolingUnit1'})
RETURN DISTINCT s.name AS supplier, c.id AS component
```

Here the label `Supplier` must be set at load time, and the country rule becomes a database constraint or application code.

### 7.3 When not to build an ontology

- One team, one warehouse, mostly aggregate questions: a metrics layer and good column descriptions go further for less.
- No named owner for each concept. An unowned ontology is out of date within a quarter.
- The goal is "better RAG" over one document set with single-hop questions; the evaluation in section 4.2 favours plain retrieval there.
- You cannot write ten competency questions: there are no requirements yet.

### 7.4 Governance and cost

The Olympia paper notes that enterprises "rarely have the governance structures of standardisation bodies". The real costs are agreement between domain owners, mapping maintenance when sources change, and review of LLM-proposed changes. Keep the model small, and choose the weakest formalism that answers the competency questions (often RDFS plus SHACL; an OWL 2 profile when inference earns its cost).

### 7.5 A starting checklist

1. Write 10 to 20 competency questions with the people who will ask them.
2. Put the metric definitions those questions need in a semantic layer first.
3. Model only the classes and relations the questions use; name an owner for each.
4. Decide which rules are inference (OWL) and which are validation (SHACL), and in which order they run.
5. Map to existing tables before copying data.
6. Expose three agent tools: describe, query (read-only), validate. Log every query.
7. Gate LLM-extracted facts behind validation and keep their provenance.
8. Turn the competency questions into an evaluation set; track accuracy, error and "I don't know" rates separately.
9. Version the ontology and review every change like code, including changes drafted by a model.

### 7.6 Open questions

- RDF 1.2, SPARQL 1.2 and SHACL 1.2 are not final; triple terms and `sh:agentInstruction` may change.
- Evidence is thin: the clearest accuracy results come from one benchmark in one domain, and GraphRAG comparisons depend on task and judging protocol.
- There is no agreed quality measure for an ontology that captures business value and not only logical consistency (an open question in the Olympia paper).
- Which ontology changes can be delegated to LLMs is not known (another Olympia open question). I would not delegate acceptance.

## Sources

- [Forrester: Build Meaning Before Machines: Why Semantics, Ontologies, And Knowledge Graphs Matter For Agentic AI (2 June 2026)](https://www.forrester.com/blogs/build-meaning-before-machines-why-semantics-ontologies-and-knowledge-graphs-matter-for-agentic-ai/)
- [Tzitzikas, Ntarmos et al., Towards Trustworthy AI Agents through Ontologies, Knowledge Graphs and Agent Memory Management (arXiv 2611.41223)](https://arxiv.org/abs/2611.41223)
- [Hogan et al., Knowledge Graphs (arXiv 2003.02320)](https://arxiv.org/abs/2003.02320)
- [W3C: RDF 1.2 Concepts and Abstract Data Model](https://www.w3.org/TR/rdf12-concepts/)
- [W3C: RDF 1.2 Turtle](https://www.w3.org/TR/rdf12-turtle/)
- [W3C: list of RDF 1.2 documents and statuses](https://www.w3.org/TR/?filter-tr-name=rdf+1.2)
- [W3C: SPARQL 1.2 Query Language](https://www.w3.org/TR/sparql12-query/)
- [W3C: list of SPARQL 1.2 documents and statuses](https://www.w3.org/TR/?filter-tr-name=sparql+1.2)
- [W3C: SHACL 1.2 Core](https://www.w3.org/TR/shacl12-core/)
- [W3C: list of SHACL documents and statuses](https://www.w3.org/TR/?filter-tr-name=shacl)
- [W3C: OWL 2 Document Overview (Second Edition)](https://www.w3.org/TR/owl2-overview/)
- [W3C: OWL 2 Profiles (Second Edition)](https://www.w3.org/TR/owl2-profiles/)
- [W3C: R2RML, RDB to RDF Mapping Language](https://www.w3.org/TR/r2rml/)
- [ISO/IEC 39075:2024 GQL (IEC webstore)](https://webstore.iec.ch/en/publication/94107)
- [neosemantics (n10s), Neo4j Labs](https://neo4j.com/labs/neosemantics/)
- [Mihindukulasooriya et al., Text2KGBench (arXiv 2308.02357)](https://arxiv.org/abs/2308.02357)
- [Edge et al., From Local to Global: A Graph RAG Approach to Query-Focused Summarization (arXiv 2404.16130)](https://arxiv.org/abs/2404.16130)
- [Han et al., RAG vs. GraphRAG: A Systematic Evaluation and Key Insights (arXiv 2502.11371)](https://arxiv.org/abs/2502.11371)
- [Sequeda, Allemang, Jacob, benchmark on the role of knowledge graphs in LLM question answering over enterprise SQL databases (arXiv 2311.07509)](https://arxiv.org/abs/2311.07509)
- [Allemang, Sequeda, Increasing the LLM Accuracy for Question Answering: Ontologies to the Rescue! (arXiv 2405.11706)](https://arxiv.org/abs/2405.11706)
- [OpenMetadata documentation: MCP tools reference](https://docs.open-metadata.org/latest/how-to-guides/mcp/reference)
- [Lin et al., A Formal Diagnostic Framework for Graph Repair Systems (arXiv 2507.22419)](https://arxiv.org/abs/2507.22419)
- [Rasmussen et al., Zep: A Temporal Knowledge Graph Architecture for Agent Memory (arXiv 2501.13956)](https://arxiv.org/abs/2501.13956)
- [Lippolis et al., Ontology Generation using Large Language Models (arXiv 2503.05388)](https://arxiv.org/abs/2503.05388)
- [Qiang, Wang, Taylor, Agent-OM: Leveraging LLM Agents for Ontology Matching (arXiv 2312.00326)](https://arxiv.org/abs/2312.00326)
- [Zhang et al., Toward Effective and Reliable LLM Agents via Dynamic Ontology (arXiv 2608.22974)](https://arxiv.org/abs/2608.22974)
- [Apache Ossie (incubating): project site](https://ossie.apache.org/)
- [Apache Ossie: The New Name for Open Semantic Interchange (10 July 2026)](https://ossie.apache.org/updates/ossie-enters-apache-incubator/)
- [Apache Ossie core specification (draft)](https://github.com/apache/ossie/blob/main/core-spec/spec.md)
- [Apache Ossie ontology specification (unreleased)](https://github.com/apache/ossie/blob/main/ontology/ontology.md)
