---
title: "Distributed LLM Inference on Kubernetes at the End of 2026: Inference Gateways, llm-d 1.0 and GKE"
layout: post
date: 2026-11-04
description: "Why round-robin load balancing fails for LLMs, how the Gateway API Inference Extension and llm-d 1.0 route on KV cache and queue state, and what GKE Inference Gateway manages for you."
image: "ntop.jpg"
cover: "covers/llm-inference-kubernetes-llm-d.svg"
categories: ["Artificial Intelligence", "Cloud Computing", "DevOps"]
---

Serving a large language model (LLM) on Kubernetes looks, at first, like serving any other HTTP backend: put model server pods behind a Service, add a Gateway, scale on CPU or GPU usage. Under real traffic this wastes accelerators: a Service spreads requests evenly, while LLM requests are anything but even. One prompt is 50 tokens, the next 50,000; one replica already holds a conversation's cached context, the others do not.

Over 2025 and 2026, the community built a stack for this: the **Gateway API Inference Extension**, which adds inference-aware routing to standard gateways; **llm-d**, a distributed inference framework that reached version 1.0 in October 2026 and is a CNCF sandbox project; and supporting pieces such as **LeaderWorkerSet** and **Dynamic Resource Allocation**. On Google Cloud, **GKE Inference Gateway** packages the same ideas as a managed service, in single-cluster and multi-cluster forms.

This post explains why the classic approach fails, how each layer works, and when the added complexity is worth it. All sources are public and linked at the end. I did not deploy or benchmark any of this; the YAML snippets are illustrative, based on the official docs, and were not run on a live system. Every performance figure is the vendor's own claim and is attributed as such.

## 1. Why round-robin fails for LLM inference

A Kubernetes Service, or a typical L7 load balancer, distributes requests with round-robin, random choice or least-connections. These algorithms assume requests cost roughly the same and that any replica can serve any request equally well. Neither holds for LLMs. The CNCF write-up of the inference extension puts it simply: "Traditional load balancing algorithms may not be well-suited for AI/LLM model backends."

Three properties of LLM serving explain why.

**The KV cache.** A transformer generating text keeps, for every token already processed, intermediate attention tensors called keys and values. This **KV cache** lives in accelerator memory and grows with the length of the prompt plus the generated output. Its size, not compute, often limits how many requests a replica can run at once. Two replicas with the same number of open connections can be in very different states.

**Prefix caching.** Many requests share a beginning: the same system prompt, the same retrieved documents, the earlier turns of a chat, or the same repository context for a coding agent. Model servers such as vLLM can reuse the KV cache for a shared prefix instead of recomputing it. vLLM's design notes describe hashing "each kv-cache block by the tokens in the block and the tokens in the prefix before the block", so identical prefixes map to identical cached blocks. That reuse only happens if the request lands on the replica that holds those blocks. Round-robin sends it elsewhere most of the time, and the expensive prompt-processing step is repeated.

**Queue depth and variable cost.** Processing the prompt (the **prefill** phase) is compute-heavy and scales with prompt length. Generating tokens one by one (the **decode** phase) is limited by memory bandwidth and lasts as long as the output. Three long-context requests in a queue can delay the next request more than ten short chats. Only the model server's own metrics show this.

Two latency metrics capture the result: **time to first token (TTFT)**, dominated by queueing and prefill, and **time per output token (TPOT)**, dominated by decode. Ignoring cache and queue state hurts both.

## 2. The Gateway API Inference Extension

The Gateway API Inference Extension is "an official Kubernetes project that optimizes self-hosting Generative Models on Kubernetes", driven by the WG-Serving working group and SIG-Network. Its key idea is to keep the standard Gateway API (Gateway, HTTPRoute) and plug a routing brain into any gateway that supports Envoy's External Processing (ext-proc) protocol.

### 2.1 InferencePool

An **InferencePool** is a "set of endpoints running a model server framework": a label selector over model server pods, the ports to target, and a reference to the component that chooses among them. It plays the role a Service plays for ordinary backends. It "has been graduated to v1 and is considered stable" (`inference.networking.k8s.io/v1`):

```yaml
# Illustrative, adapted from the InferencePool API reference
apiVersion: inference.networking.k8s.io/v1
kind: InferencePool
metadata:
  name: vllm-qwen3-32b
spec:
  selector:
    matchLabels:
      app: vllm-qwen3-32b
  targetPorts:
    - number: 8000
  endpointPickerRef:
    name: vllm-qwen3-32b-epp
    port:
      number: 9002
    failureMode: FailOpen
```

`failureMode: FailOpen` lets the gateway pick an endpoint itself if the picker fails, trading routing quality for availability. An HTTPRoute then targets the pool instead of a Service:

```yaml
# Illustrative, adapted from the GKE Inference Gateway deployment guide
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: llm-route
spec:
  parentRefs:
  - name: inference-gateway
  rules:
  - matches:
    - path:
        type: PathPrefix
        value: /
    backendRefs:
    - name: vllm-qwen3-32b
      group: "inference.networking.k8s.io"
      kind: InferencePool
```

### 2.2 The Endpoint Picker

The **Endpoint Picker (EPP)** is consulted by the gateway, through ext-proc, for every request. It reads the request (including the model name in an OpenAI-style body), uses metrics from the model servers, and returns the pod the gateway should forward to.

An important change happened in 2026. In release v1.6.0 (August 2026), the full-featured EPP, body-based routing and the latency predictor moved out of the extension's repository into the llm-d project, and the extension kept a "Lightweight EPP" as a reference implementation for conformance testing. The same release made `endpointPickerRef` optional and removed the extension's alpha APIs (InferenceObjective, InferenceModelRewrite, EndpointPickerConfig). For production, the project's site points to existing pickers "such as llm-d-router". In practice, the extension defines the API contract and llm-d supplies the main implementation.

## 3. llm-d 1.0

llm-d describes itself as a Kubernetes-native distributed inference stack. It was founded by Google, Red Hat, IBM Research, CoreWeave and NVIDIA, accepted into the CNCF at the **Sandbox** level (announced March 24, 2026), and released **version 1.0 on October 20, 2026** at PyTorch Conference North America. Sandbox is the CNCF's entry maturity level; the 1.0 label is the more relevant signal of stability.

### 3.1 Architecture

The v1.0 architecture docs define seven areas; the most relevant here:

| Area | What it does |
|---|---|
| Router | Entry point. InferencePool, the Endpoint Picker, flow control, and a latency predictor that estimates TTFT and TPOT with online regression models |
| Model servers | vLLM by default; SGLang and TensorRT-LLM are also supported |
| Disaggregation | Prefill and decode on separate workers; wide expert parallelism for large Mixture-of-Experts models |
| KV cache management | Prefix-cache-aware routing, KV cache indexing, offloading to CPU and SSD tiers, peer-to-peer cache sharing |
| Orchestration | LeaderWorkerSet for multi-node pod groups, DisaggregatedSet for prefill/decode topologies |
| Autoscaling | Driven by EPP metrics through KEDA, plus SLO-aware control |

### 3.2 How the router scores endpoints

The scheduler runs a **Filter, Score, Pick** pipeline for each request. Filters remove ineligible endpoints. Each scorer returns a value between 0 and 1, multiplied by a weight; the weighted scores are summed, and the default picker takes the highest. Scorers named in the docs include `queue-scorer` ("Prefers endpoints with shorter request queues"), `kv-cache-utilization-scorer`, `prefix-cache-scorer` ("Scores based on the length of the prefix cache match"), `running-requests-size-scorer` and `token-load-scorer`. A minimal configuration, condensed from the docs:

```yaml
# Illustrative, condensed from the llm-d EPP configuration docs
apiVersion: llm-d.ai/v1
kind: EndpointPickerConfig
plugins:
- type: prefix-cache-scorer
- type: queue-scorer
schedulingProfiles:
- name: default
  plugins:
  - pluginRef: prefix-cache-scorer
    weight: 3.0
  - pluginRef: queue-scorer
    weight: 2.0
```

The weights express a trade-off: too much cache affinity creates hotspots on the replica holding a popular prefix; too much weight on queue length throws away cache reuse.

### 3.3 Approximate versus precise prefix-cache routing

llm-d offers two ways to know which replica holds which prefix:

- **Approximate.** The EPP has no tokenizer. It estimates tokens from characters, splits the prompt into blocks (64 tokens by default), and remembers in an LRU index where it recently sent each prefix. No model server integration is needed, but the index can drift from reality, for example when a pod evicts a prefix under memory pressure.
- **Precise.** Model servers such as vLLM emit events over ZeroMQ when KV blocks are added or evicted. A KV-Cache Indexer in the EPP subscribes to them and keeps a global view of which token blocks are on which pods, and exact token IDs come from vLLM's render endpoint. It costs more resources and requires model servers that emit KV events; the docs position it for "complex, high-scale production serving".

### 3.4 What 1.0 adds

According to the release announcement, version 1.0 focuses on operating the stack after the first deployment:

- **Multi-tenant flow control.** Per-flow queues, dispatch by priority then fair cycling across tenants, requests held in the router instead of overloaded backends, and probabilistic load shedding under saturation. Defaults remain first-come-first-served until operators opt in.
- **Zero-downtime operations.** A hot-standby EPP for router high availability, and DisaggregatedSet to roll prefill and decode replicas together with revision-aware routing.
- **A stable v1 configuration API.**
- **Agent-aware serving.** Session-aware routing ("sticky-until-saturated" affinity), turn-priority scheduling and native state for the Responses API (`previous_response_id`).
- **Topology-aware accelerator scheduling** through Dynamic Resource Allocation.

The announcement lists results reported by adopters. These are their claims, not independent measurements: AWS reports "up to a 70% increase in tokens per second" compared with standard vLLM; Tesla and Red Hat report a "3x increase in output tokens per second" and a 2x TTFT reduction from prefix-cache-aware routing for Llama 3.1 70B on AMD MI300X; Google reports, for its Vertex AI production traffic, a TTFT reduction of more than 35% and a prefix cache hit rate going from 35% to 70%.

## 4. Prefill/decode disaggregation

The llm-d docs summarize the motivation: prefill is "compute- and FLOPs-bound", decode is "memory-bandwidth-bound", and running both on the same accelerator "leads to pipeline interference and head-of-line blocking".

**Disaggregation** runs prefill and decode in separate pods (labelled `role=prefill` and `role=decode`). The EPP routes a request to a prefill worker, which computes the KV cache and transfers it to a decode worker, which then generates the output. The two pools can be sized and scaled independently.

The transfer is the cost. KV blocks move through NIXL, a transfer library, and the docs are direct about the network: NIXL "works over TCP, but RDMA networking (InfiniBand, RoCE, EFA) is highly recommended for production", and prefill and decode pods should sit "on nodes connected by a high-bandwidth fabric". The well-lit path guide notes that "Performance benchmarks for this configuration are not part of this guide", and its router setting for prefill throughput is calibrated for one model on one accelerator type, to be re-measured for anything else. Disaggregation is a tuning exercise, not a switch. The docs give no thresholds, but the reasoning points to long prompts on large models and clusters that already have an RDMA fabric; on short prompts over commodity networking, transfer overhead may cancel the gain. Measure before adopting.

On the Google side, the GA announcement of GKE Inference Gateway (September 2025) mentioned a 60% throughput improvement from disaggregated serving, without naming the baseline in the post.

## 5. The Kubernetes building blocks underneath

### 5.1 LeaderWorkerSet

Models too large for one node are sharded across several pods that must be managed as one unit. **LeaderWorkerSet (LWS)** treats "a group of a single leader and a set of workers" as a replica: a "super pod" that is scaled, placed and rolled out as a whole, with optional all-or-nothing restart if any member fails. The LWS site lists v1.1.0 as the current stable version. llm-d's prefill/decode guide requires LWS v0.11.1 or newer with the DisaggregatedSet API enabled. For multi-node engines, only the leader (rank 0) pod serves the API, so routing must target leaders, a detail the GKE multi-cluster benchmark post calls out.

### 5.2 Dynamic Resource Allocation

Classic device plugins expose accelerators as opaque counters (`nvidia.com/gpu: 4`). **Dynamic Resource Allocation (DRA)** lets drivers publish devices with attributes through ResourceSlices, administrators define DeviceClasses, and workloads request devices through ResourceClaims or ResourceClaimTemplates. The scheduler then places the pod on a node that can reach the allocated devices. The Kubernetes documentation marks DRA "Stable since Kubernetes v1.35" (first available in v1.30). One limitation worth knowing: the scheduler does not support preemption for DRA resources. For inference, DRA matters because GPU and NIC placement affects KV transfer performance; llm-d's guides use DRA-based network drivers (DRANET) for this.

## 6. The managed option: GKE Inference Gateway

GKE Inference Gateway is Google's managed implementation. Its documentation states that it "is powered by the `llm-d` Router". Google announced it **generally available on September 11, 2025**.

### 6.1 Single cluster

Documented features include prefix-cache-aware routing, model-aware routing from the request body, multiplexed LoRA adapters, priority-based serving, Horizontal Pod Autoscaler scaling on model server metrics (KV cache hits, GPU or TPU utilization, queue length), and Model Armor safety checks. Predicted latency-based routing is labelled **Preview**. There is no additional charge for the gateway itself; you pay for the underlying resources.

Practical constraints from the docs, as of early November 2026:

- Only the `gke-l7-regional-external-managed` and `gke-l7-rilb` GatewayClasses are supported.
- GKE 1.32.3 or later; the v1 InferencePool CRD is installed by default from 1.34.0-gke.1626000.
- An InferencePool supports up to eight `targetPorts`.
- The gateway "does not retry streaming responses"; a failed stream ends with an error.

Google's figures, all vendor claims: the GA post says prefix-aware routing "improves TTFT latency by up to 96%" at peak throughput for prefix-heavy workloads compared with other clouds. A March 2026 Google post adds, for Vertex AI, a 52% P95 latency improvement on bursty chat workloads, alongside the 35% TTFT figure quoted above.

### 6.2 Multi-cluster

Multi-cluster GKE Inference Gateway was announced in **Preview on March 18, 2026**. I found no public GA announcement as of early November 2026, and the docs pages I read carry no launch-stage label, so treat it as Preview until the release notes say otherwise.

A **config cluster** holds Gateway and HTTPRoute resources; **target clusters** run the models. Annotating an InferencePool in a target cluster with `networking.gke.io/export: "True"` creates a `GCPInferencePoolImport` in the config cluster, which an HTTPRoute references with `group: networking.gke.io`. The setup guide uses the `gke-l7-cross-regional-internal-managed-mc` GatewayClass and requires GKE 1.34.1-gke.1127000 or later. Limits: all clusters in the same VPC network, no Model Armor, and a 50-NEG limit per backend service that, in a typical three-zone setup with a multi-port pool, caps aggregation at two clusters.

Routing across clusters uses the EPP's metrics, such as KV cache utilization, rather than round-robin. In a September 2026 post, Google reports a three-cluster benchmark (US and Europe, an MoE model served with SGLang) in which the gateway spilled traffic to other regions once the primary cluster passed 40% KV cache utilization, added "less than 1% overhead", and delivered "99.5% of the throughput of a direct, local cluster call".

## 7. Practical guidance

**When the inference gateway layer is worth it**

- Several replicas of the same model, with traffic heavy enough that replicas queue.
- Workloads with shared prefixes: long system prompts, RAG over a common corpus, multi-turn chat, coding agents.
- Several tenants or priorities sharing one pool, or many LoRA adapters on one base model.

**When it probably is not**

- A single replica, or very low traffic: there is nothing to choose between.
- Workloads with no prefix reuse and uniform request sizes.
- Teams without capacity to operate another component on the request path; the failure mode of the picker becomes an availability decision.

**Adoption checklist**

1. Measure TTFT, TPOT, queue length and KV cache utilization per replica behind your current Service.
2. Introduce an InferencePool with an EPP using queue and KV-utilization scoring, then add prefix-cache scoring; compare against the baseline.
3. Start with approximate prefix routing; move to precise routing only if hit rates disappoint.
4. Consider prefill/decode disaggregation only for long-context, large-model workloads on an RDMA fabric, and plan calibration time.
5. Use LWS for multi-node models and DRA where device and NIC topology matters.
6. Check API versions: the alpha InferencePool (`inference.networking.x-k8s.io`) is deprecated; InferenceObjective now lives outside the core extension.

**Open questions and limits**

- Nearly all performance numbers come from vendors and adopters, with little published methodology; gains depend on prefix overlap and traffic shape.
- The split between the inference extension and llm-d changed in 2026; expect more movement.
- Multi-cluster on GKE is still Preview as far as I could confirm.

## Sources

- [Gateway API Inference Extension: documentation home](https://gateway-api-inference-extension.sigs.k8s.io/)
- [Gateway API Inference Extension: InferencePool API type](https://gateway-api-inference-extension.sigs.k8s.io/api-types/inferencepool/)
- [Gateway API Inference Extension: GitHub releases](https://github.com/kubernetes-sigs/gateway-api-inference-extension/releases)
- [llm-d: Architecture (v1.0 docs)](https://llm-d.ai/docs/architecture)
- [llm-d: Request scheduling](https://llm-d.ai/docs/architecture/router/scheduling)
- [llm-d: EPP configuration](https://llm-d.ai/docs/architecture/router/configuration)
- [llm-d: Prefix-cache aware routing](https://llm-d.ai/docs/architecture/kv-management/prefix-cache-aware-routing)
- [llm-d: Disaggregation](https://llm-d.ai/docs/architecture/disaggregation)
- [llm-d: Prefill/decode disaggregation well-lit path](https://llm-d.ai/docs/well-lit-paths/foundations/pd-disaggregation)
- [llm-d v1.0: State-of-the-art inference, ready for Day 2 (October 20, 2026)](https://llm-d.ai/blog/llm-d-v1.0-state-of-the-art-inference-ready-for-day-2)
- [vLLM: Automatic prefix caching design](https://docs.vllm.ai/en/latest/design/prefix_caching.html)
- [LeaderWorkerSet: Overview](https://lws.sigs.k8s.io/docs/overview/)
- [Kubernetes: Dynamic Resource Allocation](https://kubernetes.io/docs/concepts/scheduling-eviction/dynamic-resource-allocation/)
- [Google Cloud: About GKE Inference Gateway](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/about-gke-inference-gateway)
- [Google Cloud: Deploy GKE Inference Gateway](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/deploy-gke-inference-gateway)
- [Google Cloud: About multi-cluster GKE Inference Gateway](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/about-multi-cluster-inference-gateway)
- [Google Cloud: Set up the multi-cluster GKE Inference Gateway](https://docs.cloud.google.com/kubernetes-engine/docs/how-to/setup-multicluster-inference-gateway)
- [Google Cloud blog: GKE Inference Gateway and Quickstart are GA (September 11, 2025)](https://cloud.google.com/blog/products/ai-machine-learning/gke-inference-gateway-and-quickstart-are-ga)
- [Google Cloud blog: llm-d officially a CNCF Sandbox project (March 24, 2026)](https://cloud.google.com/blog/products/containers-kubernetes/llm-d-officially-a-cncf-sandbox-project)
- [Google Cloud blog: Multi-cluster GKE Inference Gateway preview (March 18, 2026)](https://cloud.google.com/blog/products/containers-kubernetes/multi-cluster-gke-inference-gateway-helps-scale-ai-workloads)
- [Google Cloud blog: Global AI routing with <1% overhead on multi-cluster GKE Inference Gateway (September 22, 2026)](https://cloud.google.com/blog/products/containers-kubernetes/gpu-and-tpu-utilization-with-multi-cluster-gke-inference-gateway)
- [CNCF blog: Welcome llm-d to the CNCF (March 24, 2026)](https://www.cncf.io/blog/2026/03/24/welcome-llm-d-to-the-cncf-evolving-kubernetes-into-sota-ai-infrastructure/)
- [CNCF blog: Deep dive into the Gateway API Inference Extension (April 2025)](https://www.cncf.io/blog/2025/04/21/deep-dive-into-the-gateway-api-inference-extension/)
- [TechTarget: CNCF's llm-d 1.0 tackles high AI inference costs (October 20, 2026)](https://www.techtarget.com/it-infrastructure/news/366652343/CNCFs-llm-d-10-tackles-high-AI-inference-costs)
