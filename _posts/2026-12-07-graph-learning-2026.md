---
title: "Graph Learning in 2026: Tuned Baselines, Better Benchmarks and the Foundation Model Question"
layout: post
date: 2026-12-07
description: "Recent studies keep finding that well-tuned classic GNNs match newer models. What that says about benchmarks, and where graph foundation models stand at the end of 2026."
image: "graph.jpg"
cover: "covers/graph-learning-2026.svg"
categories: ["Machine Learning", "Graph Learning"]
---

Graph neural networks (GNNs) learn from data shaped as a network: atoms in a molecule, papers citing each other, products bought together, points on a weather mesh. For several years, the field produced a steady stream of new architectures, each reported to beat the previous one. Since 2023, a different kind of paper has gained attention: careful re-evaluations showing that much of this progress shrinks, or disappears, when older models are tuned properly and the benchmarks are cleaned.

This post summarizes that shift, the response it triggered on benchmarks, and the open question of 2026: do pretrained **graph foundation models** already beat a well-tuned GNN trained from scratch?

All sources are public papers, linked at the end. The figures quoted come from the papers' abstracts or tables; I did not re-run their experiments.

## 1. A quick refresher: what a GNN does

A GNN computes a representation for each node by repeatedly combining the node's own features with those of its neighbours. This step is called **message passing**. After two or three rounds, each node "knows" about its local neighbourhood, and a final layer predicts a label (node classification), the existence of a link (link prediction) or a property of the whole graph (graph classification).

The classic models differ mainly in how they combine neighbours:

- **GCN** averages neighbour features with a normalisation based on node degrees.
- **GraphSAGE** keeps the node's own representation separate from the aggregated neighbours, then combines both.
- **GAT** learns attention weights, so some neighbours count more than others.
- **Graph transformers (GTs)** let every node attend to many other nodes, not only its direct neighbours, usually with positional information derived from the graph structure.

One concept explains much of what follows: **homophily**, the tendency of connected nodes to share the same label. In a citation network, papers mostly cite papers from the same field, so homophily is high. In other graphs, linked nodes tend to be different (heterophily), and naive neighbour averaging can blur the signal instead of reinforcing it.

## 2. Classic GNNs are strong baselines

In 2024, Luo, Shi and Wu revisited GCN, GAT and GraphSAGE against recent graph transformers on node classification. Their paper, published at NeurIPS 2024, reports that classic GNNs with "slight hyperparameter tuning" match "or even [exceed] that of recent GTs across 17 out of the 18 diverse datasets examined". They conclude that "the previously reported superiority of GTs may have been overstated due to suboptimal hyperparameter configurations in GNNs."

The tuning involved standard techniques rather than new ideas: normalisation layers, dropout, residual connections and network depth. The point is methodological. When a new model is tuned carefully and its baselines are taken from older papers with default settings, the comparison measures tuning effort as much as architecture.

## 3. The heterophily benchmark problem

Heterophily was a natural place for specialised architectures, since plain neighbour averaging is expected to struggle there. A paper by Platonov, Kuznedelev, Diskin, Babenko and Prokhorenkova (arXiv 2302.11640) looked at the datasets most often used to show progress in this setting. It found "a large number of duplicate nodes in the datasets Squirrel and Chameleon", which leaks information between training and test sets. On a new set of heterophilous graphs, it reports that "standard GNNs achieve strong results [...], almost always outperforming specialized models."

The paper proposed replacement datasets of varying properties. Two of them illustrate the range:

| Dataset | Nodes | Edges | Classes | Edge homophily | Adjusted homophily |
|---|---|---|---|---|---|
| roman-empire | 22,662 | 32,927 | 18 | 0.05 | -0.05 |
| amazon-ratings | 24,492 | 93,050 | 5 | 0.38 | 0.14 |

*Source: Table 3 of Platonov et al. Adjusted homophily corrects for class imbalance: values near zero or below mean that neighbours share labels no more often than chance would predict.*

These datasets are now common in papers on heterophily. They are not the last word either: the debate has since moved to how baselines are configured and compared, which is the subject of the next section.

## 4. From "better models" to "better benchmarks"

In February 2025, a group of twelve researchers from academia and industry published a position paper with a deliberately sharp title: *Graph Learning Will Lose Relevance Due To Poor Benchmarks*. They argue that "current benchmarking practices often lack focus on transformative, real-world applications" and risk "incentivizing overfitting rather than fostering generalizable insights". They call for "a paradigm shift toward more meaningful benchmarks".

The same community followed up with **GraphBench** (first version December 2025, revised through May 2026). Its authors state that "existing benchmarks are insufficient for thorough evaluation" and propose "standardized evaluation protocols, including consistent dataset splits and metrics", with the aim of "establishing principled baselines for future research".

The practical message for anyone reading a graph learning paper in 2026:

- **Check the baselines.** Were they tuned with the same budget as the new model?
- **Check the splits.** Are they fixed and public, and are there several of them, with standard deviations reported?
- **Check the datasets.** Are they known to contain duplicates or leakage? Are they representative of the application you care about?

## 5. Graph foundation models: promising, not yet decisive

Following the success of large pretrained models in text and images, researchers are building **graph foundation models (GFMs)**: models pretrained on many graphs, then reused on a new graph with little or no task-specific training. The appeal is clear. A single model could serve many graphs, and teams could skip much of the per-dataset tuning.

The most recent large comparison I found is **NodeGround** (Lee, Lee, Jeong and Yoo, September 2026). The benchmark "spans 51 datasets and evaluates six GFMs alongside 15 supervised methods under two label-availability regimes." Its conclusion is cautious: "The results favor carefully tuned graph neural networks overall", and "reusing pretrained parameters does not yet provide a broadly reliable route to either stronger predictions or cheaper workflows."

This does not mean GFMs are a dead end. It means that, for node classification at least, a GFM should be compared with a properly tuned GNN before any claim of superiority. In other words, the lesson of sections 2 to 4 applies to GFMs too.

## 6. Where GNNs are already in production

The benchmark debate should not hide a fact: graph-based models already run at scale in some domains. Weather forecasting is the most visible example. Google DeepMind's GraphCast is described by its authors as "a neural network architecture, based on GNNs in an 'encode-process-decode' configuration", operating on a multi-scale mesh over the globe. More broadly, machine learning forecasts have entered operational meteorology: ECMWF states that its AIFS deterministic model "has been running operationally since 25 February 2025", with the ensemble version following on 1 July 2025.

In these settings, the graph is not an abstraction chosen for a benchmark. It is the natural shape of the problem.

## 7. What to take away

- **Tuning matters as much as architecture.** Several independent studies, from 2023 to 2026, reach the same conclusion: a carefully tuned classic GNN is a hard baseline to beat.
- **Know your graph.** Measure homophily before choosing a model. On graphs where neighbours rarely share labels, models that keep a node's own features separate from its neighbours (as GraphSAGE does) are a sensible first try.
- **Benchmarks are becoming the research topic.** Efforts such as GraphBench aim to make comparisons fairer and closer to real applications.
- **Foundation models are worth watching, not yet worth assuming.** The current evidence favours tuned supervised GNNs for node classification; this may change as pretraining data and methods improve.

For practitioners, the most useful habit is simple: before adopting a new graph model, run a tuned GCN or GraphSAGE and a plain MLP (which ignores the graph) on your own data. If the new model cannot clearly beat both, the extra complexity is probably not worth it.

## References

- Y. Luo, L. Shi, X.-M. Wu. [Classic GNNs are Strong Baselines: Reassessing GNNs for Node Classification](https://arxiv.org/abs/2406.08993). NeurIPS 2024.
- O. Platonov, D. Kuznedelev, M. Diskin, A. Babenko, L. Prokhorenkova. [A critical look at the evaluation of GNNs under heterophily: Are we really making progress?](https://arxiv.org/abs/2302.11640). arXiv 2302.11640.
- M. Bechler-Speicher et al. [Position: Graph Learning Will Lose Relevance Due To Poor Benchmarks](https://arxiv.org/abs/2502.14546). arXiv 2502.14546, February 2025.
- T. Stoll et al. [GraphBench: Next-generation graph learning benchmarking](https://arxiv.org/abs/2512.04475). arXiv 2512.04475, December 2025 (revised May 2026).
- J. Lee, D. Lee, M. Jeong, J. Yoo. [NodeGround: A Node Classification Benchmark in the Graph Foundation Model Era](https://arxiv.org/abs/2609.39673). arXiv 2609.39673, September 2026.
- R. Lam et al. [GraphCast: Learning skillful medium-range global weather forecasting](https://arxiv.org/abs/2212.12794). arXiv 2212.12794.
- ECMWF. [AIFS Machine Learning data](https://www.ecmwf.int/en/forecasts/dataset/aifs-machine-learning-data).
