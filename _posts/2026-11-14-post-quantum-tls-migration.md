---
title: "Post-Quantum TLS in Late 2026: What Is Standard, What Is Deployed, and What Architects Should Plan"
layout: post
date: 2026-11-14
description: "Where the post-quantum migration of TLS stands in mid-November 2026: NIST standards, hybrid X25519MLKEM768, adoption figures, certificates, official deadlines, and a phased plan for platform architects."
image: "cloud.jpg"
cover: "covers/post-quantum-tls-migration.svg"
categories: ["Computer Science", "Cloud Computing"]
---

In 2026 the post-quantum migration of TLS stopped being a research topic and became a set of dated obligations. The hybrid key exchange that browsers already ship by default is now an IETF standard, NIST finalised its transition report on 27 October 2026, and US federal policy now puts 2030 and 2031 deadlines on the most sensitive systems. The certificate side of TLS is still unsettled: there is no publicly trusted post-quantum certificate, and no agreement yet on how to get one.

This post describes where things stand as of mid-November 2026 for cloud and platform architects: the threat model, the algorithms and their standards, TLS key exchange and its measured adoption, the certificate problem, the official timelines, what the three large cloud providers document, and then the architecture work itself, with a phased plan, a checklist and open questions.

All sources are public and linked at the end: NIST publications, IETF documents, vendor documentation and release notes, plus one secondary source, DigiCert's guide on post-quantum TLS migration. I did not run tests or benchmarks for this post; every figure is quoted from its source, and the command snippets are illustrative and were not run against a live system.

## 1. The threat model splits the work in two

A **cryptographically relevant quantum computer** (CRQC) is a quantum computer large enough to break RSA and elliptic-curve cryptography. None is known to exist. The urgency comes from **harvest now, decrypt later** (HNDL), in which, as NIST IR 8547 puts it, "adversaries collect encrypted data now with the goal of decrypting it once quantum technology matures."

TLS uses public-key cryptography for two different jobs, and HNDL affects only one of them:

- **Key exchange** establishes the session keys. A recorded session whose key exchange used only X25519 or ECDH can be decrypted later. The exposure is retroactive.
- **Authentication** (the certificate and the handshake signature) proves who the server is at connection time. Forging a signature requires a CRQC during the handshake; a recorded handshake cannot be forged afterwards.

This is why every source I read gives the same order: key exchange now, authentication with more care. NIST says it "expects to prioritize the migration to quantum-resistant key-establishment schemes" for "interactive protocols like TLS and Internet Key Exchange (IKE)". Authentication is less urgent but takes longer, because it involves certificate authorities, root stores and every client that validates a chain.

## 2. The algorithms and their standards

A **KEM** (key-encapsulation mechanism) is, in NIST's words, a scheme "used to establish a shared secret key between two parties communicating over a public channel". In TLS it replaces the Diffie-Hellman exchange. NIST released its three principal post-quantum standards in August 2024.

| Standard | Algorithm | Purpose | Status as of mid-November 2026 |
|---|---|---|---|
| FIPS 203 | ML-KEM (from CRYSTALS-Kyber) | Key establishment | Final, August 2024 |
| FIPS 204 | ML-DSA (from CRYSTALS-Dilithium) | Signatures | Final, August 2024 |
| FIPS 205 | SLH-DSA (from SPHINCS+) | Hash-based signatures | Final, August 2024 |
| FIPS 206 (planned) | FN-DSA (from FALCON) | Signatures, additional alternative | In development, no final standard |
| Number not confirmed | HQC-KEM | Key establishment, alternative to ML-KEM | Selected 11 March 2025, FIPS in development |

On the two unfinished items, the final IR 8547 says only that "A FIPS that specifies HQC-KEM is under development" and that NIST "is developing a FIPS that specifies a digital signature algorithm derived from FALCON". I found no NIST publication date for either.

For parameter choice, IR 8547 is direct: "NIST recommends using ML-KEM-768 as the default parameter set, as it provides a large security margin at a reasonable performance cost." Symmetric cryptography at 128 bits of classical security or more is far less affected.

## 3. Key exchange: hybrid X25519MLKEM768

### 3.1 What hybrid means and where the standard is

A **hybrid** key exchange runs a classical algorithm and a post-quantum one together and derives the session key from both, so the session stays secure if at least one of them holds. NIST accepts hybrids but notes they "add complexity" and are "typically expected to be temporary measures that lead to a second transition" to post-quantum-only cryptography.

For TLS 1.3 the IETF finished the two base documents this year:

- **RFC 9954**, "Hybrid Key Exchange in TLS 1.3" (Informational, July 2026), defines the general construction.
- **RFC 10024**, "Post-Quantum Traditional (PQ/T) Hybrid Key Agreement Mechanisms for TLS 1.3" (Proposed Standard, August 2026), defines three named groups. Only `X25519MLKEM768` (code point 0x11EC) is marked Recommended in the IANA registry; `SecP256r1MLKEM768` (0x11EB) and `SecP384r1MLKEM1024` (0x11ED) are registered but not marked Recommended.

Two related documents are approved but not yet RFCs. `draft-ietf-tls-mlkem` (pure ML-KEM key agreement, without the classical half) was approved by the IESG on 3 September 2026, and `draft-ietf-tls-mldsa` (ML-DSA signatures in the TLS 1.3 handshake) on 10 September 2026. Both are Informational and sit in the RFC Editor queue, where the datatracker history shows they were briefly held after complaints and appeals. Application guidance is still a draft: `draft-ietf-uta-pqc-app-03` (July 2026) prefers hybrid and reserves pure ML-KEM for environments required to use it. All of this exists only in TLS 1.3, so moving off TLS 1.2 is a prerequisite.

### 3.2 The cost: a larger ClientHello

RFC 10024 gives the key share sizes: 1216 bytes from the client and 1120 bytes from the server for `X25519MLKEM768`, against 32 bytes each way for X25519. The structural consequence is that the ClientHello (the first handshake message) no longer fits in one network packet, and software that assumed it always would can stall or reset the connection. The Go 1.24 release notes say the switch that disables the new default "can be useful when dealing with buggy TLS servers that do not handle large records correctly, causing a timeout during the handshake".

### 3.3 Measured adoption

Cloudflare publishes the most useful measurements because it sees both sides of the connection:

- Client side: support grew from "under 3% at the start of 2024" to "over 60% in February 2026" (Radar post, 27 February 2026). Its roadmap post of 7 April 2026 says "over 65% of human traffic to Cloudflare is post-quantum encrypted".
- Origin side: the same February post reports that "approximately 10% of origins could benefit from a post-quantum-preferred key agreement today", up from under 1% at the start of 2025.

The gap between those two numbers is the point for architects. Browsers moved by default; servers and backends move only when someone upgrades them.

### 3.4 Library and client support

| Component | Hybrid `X25519MLKEM768` support, as documented |
|---|---|
| Chrome, Edge | Default since version 131 |
| Firefox | Default since 132 on desktop, 145 on Android |
| Safari | Default since Safari 26 |
| OpenSSL | 3.5.0 (8 April 2025): default key shares "offer X25519MLKEM768 and X25519" |
| Go | 1.24: enabled by default when `Config.CurvePreferences` is nil |
| Java (OpenJDK) | JDK 27 via JEP 527: enabled by default alongside classical groups |
| Node.js | Default in 24.5.0+ and 22.20.0+ |
| BoringSSL, AWS-LC, s2n-tls | Listed as supported, no version given |

The browser, Node.js and BoringSSL rows come from Cloudflare's support page (last modified 24 June 2026); the OpenSSL, Go and Java rows come from each project's own notes. A current stack negotiates the hybrid group without configuration; an older or explicitly pinned one does not. `draft-ietf-uta-pqc-app` adds that applications relying on defaults should verify what is actually negotiated.

```bash
# Illustrative, from the DigiCert guide: offer only the hybrid group and
# check that the handshake succeeds and reports it as the negotiated group
openssl s_client -connect example.com:443 -groups X25519MLKEM768

# Illustrative, from the Go 1.24 release notes: revert the default for one
# Go program while a broken peer or middlebox is being fixed
GODEBUG=tlsmlkem=0 ./my-service
```

## 4. Certificates and authentication: the unsettled half

### 4.1 Size is the core problem

ML-DSA keys and signatures are much larger than elliptic-curve ones, and a TLS handshake carries several: the certificate chain, the handshake signature, and Certificate Transparency proofs (SCTs).

| Algorithm | Public key (bytes) | Signature (bytes) |
|---|---|---|
| ECDSA P-256 | 64 | 72 |
| ML-DSA-44 | 1,312 | 2,420 |
| ML-DSA-65 | 1,952 | 3,309 |
| ML-DSA-87 | 2,592 | 4,627 |

These figures are from the DigiCert guide; the ML-DSA-44 row also appears in the Merkle Tree Certificates draft, which calculates that "two SCTs and a leaf certificate signature add 7,260 bytes of authentication overhead with ML-DSA-44". DigiCert estimates that a composite chain (root, intermediate, leaf) adds between 12 and 25 KB to the handshake compared with an ECDSA chain.

### 4.2 Three candidate models

**ML-DSA-only certificates.** The X.509 encoding is standardised (RFC 9881, October 2025). DigiCert recommends this model by default and calls the choice "a policy preference, not a critical technical decision", with ML-DSA-44 for most leaf certificates and ML-DSA-65 or ML-DSA-87 for long-lived trust anchors.

**Composite certificates.** A composite signature binds a classical and a post-quantum signature into one object, and both must verify. The LAMPS specification was published as RFC 10073 (Proposed Standard, November 2026). This is the option for organisations whose policy requires hybrid signatures.

**Merkle Tree Certificates (MTC).** Instead of sending a chain of signatures, the server sends a short proof that its certificate is included in a tree whose head the CA has signed. The draft (`draft-ietf-plants-merkle-tree-certs`, revision 08 dated 1 November 2026) is a working group document, not a standard.

### 4.3 The public web PKI has not decided

For publicly trusted certificates, none of these is available. The DigiCert guide states that the CA/Browser Forum TLS Baseline Requirements "do not permit post-quantum algorithms in publicly trusted certificates". A ballot to allow ML-DSA is in preparation; the Server Certificate Working Group minutes of 30 July 2026 record that "work continues to reconcile the two ML-DSA proposal drafts". I found no later minutes showing a vote.

Chrome's position, published on 27 February 2026, explains the delay: "Chrome has no immediate plan to add traditional X.509 certificates containing post-quantum cryptography to the" Chrome Root Store. It is betting on MTC instead: a feasibility study with Cloudflare is under way, and requirements for a quantum-resistant root store accepting only MTCs are planned for Q3 2027. Cloudflare's April roadmap targets mid-2027 for MTC-based authentication of visitor connections.

Private PKI is different. Chrome said it would support post-quantum X.509 "for use only in private PKIs", and the CA/Browser Forum minutes of 21 May 2026 record a Chrome representative stating that "ML-DSA trust anchor support for private PKI in TLS 1.3 will ship in Chrome 150". ML-DSA certificates can therefore be piloted now for internal services; public websites wait for the ecosystem.

## 5. Official timelines

| Authority | Document | Dates |
|---|---|---|
| NIST | IR 8547 final, 27 October 2026 | Quantum-vulnerable public-key algorithms deprecated after 2030, disallowed after 2035 |
| US federal policy (as summarised in IR 8547) | EO 14412 and OMB M-26-15 (24 June 2026) | High value assets and high impact systems: PQC key establishment by 31 December 2030, signatures by 31 December 2031; TLS 1.3 support by 2 January 2030 |
| EU Member States (NIS Cooperation Group) | Coordinated Implementation Roadmap v1.1, 11 June 2025 | National roadmaps and pilots by 31.12.2026; high-risk use cases completed by 31.12.2030; medium-risk by 31.12.2035 |
| UK NCSC | PQC migration timelines, 20 March 2025 | Discovery and plan by 2028; highest-priority migrations by 2031; complete by 2035 |
| Germany BSI and partners | Joint statement, November 2024 | Most sensitive use cases protected at the latest by the end of 2030 |

Three remarks. First, IR 8547 states that the 2030 to 2035 window "does not alter the earlier deadlines" for sensitive federal systems. Second, the EU roadmap is a recommendation to Member States, not a regulation; it recommends "standardised and tested hybrid solutions, whenever feasible and suitable" and says that for high-risk use cases quantum-vulnerable public-key mechanisms "shall not be used stand-alone after the end of 2030". Third, the table omits NSA's CNSA 2.0 (for US national security systems) and ANSSI: I could not open their documents at source, so I do not reproduce their dates. The one CNSA 2.0 fact I can confirm is indirect: AWS documents load balancer policies for CNSA 2.0 interoperability that use pure `MLKEM1024` rather than a hybrid.

## 6. What the cloud providers document

In general terms, and limited to what the official pages say as of mid-November 2026:

- **Google Cloud.** Application and proxy load balancers support `X25519MLKEM768` on frontend connections only. The documentation states it is enabled by default since October 2026, can be postponed with the `DEFERRED` value of the `post-quantum-key-exchange` SSL policy field, and becomes permanent after October 2027. A post of 12 August 2026 says ML-KEM, ML-DSA and SLH-DSA keys are generally available in Cloud KMS.
- **AWS.** Application and Network Load Balancers offer security policies with `PQ` in the name, supporting the three RFC 10024 groups on TLS 1.3. The recommended policy is `ELBSecurityPolicy-TLS13-1-2-Res-PQ-2025-09`. It is the console default for new HTTPS listeners, but the documentation says the CLI and CloudFormation still default to `ELBSecurityPolicy-2016-08`, which has no post-quantum group.
- **Azure.** A post of 9 November 2026 announces a phased, platform-managed rollout of `X25519MLKEM768` for inbound connections to App Service and Azure Functions, with no setting to enable, require or disable it.

```bash
# Illustrative, policy name from the AWS documentation; listener ARN is a placeholder
aws elbv2 modify-listener \
  --listener-arn "$LISTENER_ARN" \
  --ssl-policy ELBSecurityPolicy-TLS13-1-2-Res-PQ-2025-09
```

Two patterns recur. Managed front ends are moving to hybrid by default, sometimes without asking. And the Google Cloud and Azure pages cover only the client-facing connection: the hop to your backend remains yours to check. Infrastructure as code that pins an old policy name also keeps a listener classical even where the console default has moved.

## 7. The architect's work

### 7.1 Cryptographic inventory

NIST and the NCSC both start here ("beginning with cryptographic inventories"; "Carry out a full discovery exercise"). An inventory lists where public-key cryptography is used, with which algorithm and library, owned by whom, protecting data with which confidentiality lifetime. For TLS, record each termination point rather than each application.

```yaml
# Illustrative inventory record (my own format, not a standard)
- endpoint: api.example.com:443
  terminates_at: managed load balancer
  tls_versions: ["1.2", "1.3"]
  key_exchange_negotiated: X25519        # observed, not assumed
  hybrid_capable: false                  # policy pinned in IaC
  certificate: ECDSA P-256, public CA
  data_lifetime_years: 10
  hndl_exposure: high
  owner: platform-team
```

The data lifetime drives priority: data that must stay confidential into the 2030s is exposed today.

### 7.2 Crypto-agility

**Crypto-agility** is the ability to change algorithms through configuration and upgrades rather than redesign. In practice: no hard-coded group or cipher lists in application code; TLS settings centralised in a few places (ingress, mesh, shared client libraries); automated certificate rotation; and headroom in protocols and storage for much larger keys and signatures. It matters because hybrids imply a second transition, and HQC and FN-DSA are still to come.

### 7.3 Termination points and middleboxes

Draw each TLS path end to end: client, CDN, load balancer, ingress, sidecar, application, database. Each hop is a separate handshake with its own library and settings, and one classical hop across a network you do not control leaves the traffic exposed.

Then test the large ClientHello through everything that inspects traffic: firewalls, proxies, older load balancers. `draft-ietf-uta-pqc-app` discusses the fragmentation of large ClientHellos and the HelloRetryRequest fallback, which costs a round trip. As the Go note shows, failures can appear as handshake timeouts, so stage the change and watch failure rates.

### 7.4 Internal mTLS and service meshes

With mutual TLS (mTLS), where both sides present certificates, key exchange follows the TLS library of the proxy or runtime, so a library upgrade may enable hybrid without any mesh setting. Verify it rather than assume it, and check any option that pins curves. The certificate side of mTLS is a private PKI, where ML-DSA pilots are possible first; mTLS sends two chains, so the size cost is paid twice.

### 7.5 Data at rest and long-lived signatures

TLS is not the whole problem. Data keys wrapped with RSA or ECDH have the same HNDL exposure if the wrapped keys can be copied. Long-lived signatures are where authentication becomes urgent: firmware and software signing, document signatures and long-lived root certificates must still be trustworthy after a CRQC exists. The DigiCert guide also lists SSH, S/MIME, IPsec and JOSE/COSE as needing separate plans.

## 8. A phased plan, a checklist and open questions

### 8.1 Phases

1. **Now: key exchange.** Inventory, move to TLS 1.3, upgrade libraries, enable hybrid on external endpoints, then on internal hops. No new certificates are needed.
2. **2026 to 2027: authentication pilots.** Test ML-DSA issuance and validation in a private CA. Decide once between ML-DSA-only and composite.
3. **When the ecosystem is ready: public certificates.** Follow the CA/Browser Forum ballot and the MTC timeline, with certificate lifecycles automated.
4. **Before 2030: remove classical-only paths** for high-risk data, in line with the NIST and EU dates.

### 8.2 Checklist

1. List every TLS termination point and the group it actually negotiates.
2. Remove TLS 1.2-only endpoints from paths carrying long-lived confidential data.
3. Upgrade to library versions with hybrid defaults; search code and configuration for pinned groups.
4. Check infrastructure-as-code defaults for load balancer policies.
5. Test large ClientHellos through every middlebox, with rollback ready.
6. Add the negotiated key exchange group to access logs and dashboards.
7. Extend the inventory to key wrapping, code signing, SSH and VPNs.
8. Ask each vendor for dated post-quantum support.
9. Pilot ML-DSA in a private PKI; record certificate and handshake sizes.
10. Assign an owner and review the plan against the official timelines.

### 8.3 Open questions

The sources do not settle several points. Which certificate model the public web will use, and when: MTC is a draft and I found no vote on the ML-DSA ballot. When HQC and FN-DSA will be final. How long hybrids will be required or tolerated: the EU roadmap favours them, while pure ML-KEM is being specified for those who must use it. Whether regulators will turn the 2030 recommendations into obligations. And what post-quantum certificates cost in latency on constrained networks, which only measurements on your own traffic will answer.

## Sources

- [NIST IR 8547, Transition to Post-Quantum Cryptography Standards (final, 27 October 2026)](https://csrc.nist.gov/pubs/ir/8547/final)
- [NIST IR 8547, full text (PDF)](https://nvlpubs.nist.gov/nistpubs/ir/2026/NIST.IR.8547.pdf)
- [NIST Post-Quantum Cryptography project page](https://csrc.nist.gov/projects/post-quantum-cryptography)
- [NIST PQC standardization page (FN-DSA and HQC status)](https://csrc.nist.gov/projects/post-quantum-cryptography/post-quantum-cryptography-standardization)
- [RFC 9954, Hybrid Key Exchange in TLS 1.3 (datatracker)](https://datatracker.ietf.org/doc/draft-ietf-tls-hybrid-design/)
- [RFC 10024, PQ/T Hybrid Key Agreement Mechanisms for TLS 1.3 (datatracker)](https://datatracker.ietf.org/doc/draft-ietf-tls-ecdhe-mlkem/)
- [draft-ietf-tls-mlkem, ML-KEM Post-Quantum Key Agreement for TLS 1.3](https://datatracker.ietf.org/doc/draft-ietf-tls-mlkem/)
- [draft-ietf-tls-mldsa, ML-DSA in TLS 1.3](https://datatracker.ietf.org/doc/draft-ietf-tls-mldsa/)
- [draft-ietf-uta-pqc-app, PQC Recommendations for TLS-based Applications](https://datatracker.ietf.org/doc/draft-ietf-uta-pqc-app/)
- [RFC 9881, Algorithm Identifiers for ML-DSA in X.509](https://www.rfc-editor.org/rfc/rfc9881.html)
- [RFC 10073, Composite ML-DSA (datatracker)](https://datatracker.ietf.org/doc/draft-ietf-lamps-pq-composite-sigs/)
- [draft-ietf-plants-merkle-tree-certs, Merkle Tree Certificates](https://datatracker.ietf.org/doc/draft-ietf-plants-merkle-tree-certs/)
- [DigiCert, Recommendations for post-quantum TLS migration (August 2026, page updated November 2026)](https://www.digicert.com/articles/pqc/recommendations-for-post-quantum-tls-migration)
- [Cloudflare, post-quantum roadmap (7 April 2026)](https://blog.cloudflare.com/post-quantum-roadmap/)
- [Cloudflare Radar post on origin post-quantum support (27 February 2026)](https://blog.cloudflare.com/radar-origin-pq-key-transparency-aspa/)
- [Cloudflare documentation, post-quantum cryptography support](https://developers.cloudflare.com/ssl/post-quantum-cryptography/pqc-support/)
- [Chrome Security, Cultivating a robust and efficient quantum-safe HTTPS (27 February 2026)](https://blog.google/security/cultivating-a-robust-and-efficient-quantum-safe-https/)
- [CA/Browser Forum, Server Certificate Working Group minutes, 21 May 2026](https://cabforum.org/2026/05/21/2026-05-21-minutes-of-the-server-certificate-working-group/)
- [CA/Browser Forum, Server Certificate Working Group minutes, 30 July 2026](https://cabforum.org/2026/07/30/2026-07-30-minutes-of-the-server-certificate-working-group/)
- [OpenSSL 3.5 NEWS](https://github.com/openssl/openssl/blob/openssl-3.5/NEWS.md)
- [OpenSSL 3.5 release announcement (8 April 2025)](https://openssl-library.org/post/2025-04-08-openssl-35-final-release/)
- [Go 1.24 release notes](https://go.dev/doc/go1.24)
- [Inside Java, JDK 27: Post-Quantum Hybrid Key Exchange for TLS 1.3 (17 May 2026)](https://inside.java/2026/05/17/quality-heads-up/)
- [European Commission, Coordinated Implementation Roadmap for the transition to PQC (23 June 2025)](https://digital-strategy.ec.europa.eu/en/library/coordinated-implementation-roadmap-transition-post-quantum-cryptography)
- [UK NCSC, Timelines for migration to post-quantum cryptography (20 March 2025)](https://www.ncsc.gov.uk/guidance/pqc-migration-timelines)
- [BSI press release on the European joint statement (27 November 2024)](https://www.bsi.bund.de/EN/Service-Navi/Presse/Pressemitteilungen/Presse2024/241127_Post-Quantum_Cryptography.html)
- [Google Cloud, Post-quantum TLS for load balancers](https://docs.cloud.google.com/load-balancing/docs/post-quantum-tls)
- [Google Cloud, post-quantum cryptography roadmap (12 August 2026)](https://cloud.google.com/blog/products/identity-security/pqc-in-plaintext-google-clouds-post-quantum-cryptography-roadmap)
- [AWS, Security policies for your Application Load Balancer](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/describe-ssl-policies.html)
- [Azure App Service team, Preparing App Service and Azure Functions TLS for post-quantum cryptography (9 November 2026)](https://azure.github.io/AppService/2026/11/09/post-quantum-tls-app-service-azure-functions.html)
