# Rakshika — Advanced Scientific Evidence & Reproducibility Research Roadmap

Status: Research roadmap; no novelty claim is verified.  
Scope: Literature provenance, claim-to-evidence traceability, citation validation, context-aware contradiction analysis, reproducibility, and AI-assisted research auditing.

## 1. Mission

Move from scattered papers, notes, datasets, and experiment logs to a traceable research record in which claims, sources, methods, data, and results can be inspected and reproduced.

Keep these properties separate:
1. A citation exists.
2. The source is relevant.
3. The cited passage supports the claim.
4. The study method is valid for the claim.
5. The result is reproducible.

Central question: Can a provenance-preserving claim/evidence graph and structured reproducibility record improve detection of unsupported, contradicted, or non-reproducible claims compared with citation-only or conventional RAG workflows?

## 2. Research ownership

Rakshika owns literature metadata, source provenance, claim-to-passage links, citation correctness, evidence sufficiency, context-aware contradiction analysis, experiment provenance, and audit of AI-generated research claims. Raksha owns agent runtime security; Rakshika evaluates research outputs, not agent runtime defenses.

## 3. Prior-art map

| Area | Baseline | Comparison |
|---|---|---|
| Scientific fact verification | SciFact: https://aclanthology.org/2020.emnlp-main.609/ | Claim retrieval and support/refute/NEI |
| Citation-grounded generation | ALCE: https://arxiv.org/abs/2305.14627 | Citation correctness and support |
| Scientific QA | PaperQA2: https://arxiv.org/abs/2409.13740 | Retrieval and evidence-grounded answers |
| Systematic reviews | PRISMA 2020: https://www.bmj.com/content/372/bmj.n71 | Search/screening transparency |
| FAIR data | https://www.go-fair.org/fair-principles/ | Findability and reuse |
| Provenance | W3C PROV: https://www.w3.org/TR/prov-overview/ | Entity/activity/agent model |
| Artifact review | ACM policy: https://www.acm.org/publications/policies/artifact-review-and-badging-current | Artifact availability/repeatability |
| Scholarly metadata | Crossref: https://www.crossref.org/documentation/ | DOI metadata quality |
| Scholarly graph | OpenAlex: https://docs.openalex.org/ | Metadata coverage and relationships |

Review natural-language inference, citation context analysis, contradiction detection, systematic review automation, provenance graphs, and empirical reproducibility research.

## 4. Candidate research questions

### RQ1 — Claim-to-evidence traceability
Can each claim link to exact source passages and context rather than citation metadata alone?

H1: Passage-level evidence linking reduces unsupported citation acceptance compared with citation-presence-only validation.

Metrics: evidence precision/recall, support classification, source-span correctness.

### RQ2 — Context-aware contradiction
Can the system distinguish genuine disagreement from differences in population, method, dataset, period, measurement, or assumptions?

H2: Explicit study-context representation reduces false contradiction labels compared with text-only NLI.

Metrics: contradiction precision/recall, false contradiction rate, expert agreement.

### RQ3 — Reproducibility records
Can structured capture of code, data, environment, parameters, seeds, and artifacts improve independent reproduction?

H3: A structured manifest improves completeness and reduces missing reproduction inputs compared with free-form notes.

Metrics: manifest completeness, reproduction success, time-to-reproduce.

### RQ4 — AI-generated claim audit
Can an auditor identify unsupported or overgeneralized claims while abstaining when evidence is insufficient?

Metrics: unsupported claim recall, false acceptance, abstention quality, calibration.

### RQ5 — Source freshness and correction propagation
How should metadata changes, retractions, corrections, and preprint versions affect dependent claims?

Metrics: update detection delay, stale-claim rate, provenance completeness.

## 5. Advanced workstreams

### W1. Research evidence graph
Define typed entities: work/version, author, venue, dataset, method, experiment, result, claim, passage, citation, and artifact. Define activities such as retrieval, screening, extraction, annotation, experiment, analysis, and revision. Define agents as researcher, tool, or model. Use W3C PROV concepts where appropriate. Graph connectivity is not proof of truth.

### W2. Citation and passage verification
Resolve DOI/preprint metadata from authoritative sources. Store source version, access date, canonical identifiers, and permitted content checksums. Link claims to exact passages and page/section context. Classify evidence as SUPPORTS, CONTRADICTS, INSUFFICIENT, or CONTEXT_ONLY. Abstain when full text is unavailable or ambiguous. Separate metadata correctness from semantic support.

### W3. Context-aware contradiction
Represent population/sample, inclusion criteria, dataset/period, intervention/exposure, comparator, outcome definition, measurement, method, assumptions, uncertainty, and publication/correction status. Opposing numerical values alone do not prove contradiction.

### W4. Reproducibility manifests
Record protocol version, dataset source/license/checksum/splits, repository commit, dependency lockfile, runtime/OS/hardware, model/checkpoint, configuration, seeds, commands, inputs/outputs, logs, result digests, deviations, and missing dependencies. Distinguish repeatability, reproducibility, and replicability using explicitly stated discipline definitions.

### W5. AI research auditor
Decompose prose into atomic claims. Retrieve approved evidence. Verify citation existence, relevance, passage support, and claim scope. Flag unsupported extrapolation and missing caveats. Record model/version/prompt/evidence snapshot. Never fabricate DOI, quote, page number, or source. Human review remains required.

### W6. Evidence quality and uncertainty
Do not collapse research quality into one opaque score. Report source authority/version, directness, methodological validity, sample/data limits, risk of bias, statistical uncertainty, reproducibility status, conflicts of interest, and correction/retraction status separately.

### W7. Rights, privacy, and scholarly integrity
Respect publisher and dataset licenses. Store metadata and permitted excerpts only. Track sensitive data restrictions. Do not infer misconduct from automated flags. Provide correction workflows and audit history.

## 6. Experimental program

| Experiment | Baseline | Metrics |
|---|---|---|
| Citation existence vs passage support | Citation-only validator | False acceptance, evidence precision |
| Claim support classification | SciFact-style baseline | Macro-F1, abstention |
| Context-aware contradiction | Text-only NLI | Precision/recall, expert agreement |
| AI summary audit | Standard RAG answer | Unsupported claim recall |
| Reproducibility manifest | Free-form notes | Completeness, reproduction rate |
| Source version changes | Static references | Stale-claim detection delay |
| Metadata resolution | Single provider | DOI resolution precision/coverage |
| Human review | Manual workflow | Agreement, time, error rate |

Preserve benchmark splits. Keep claim, paper, and source-level splits to avoid leakage. Use human annotation guidelines and inter-annotator agreement. Include insufficient-evidence cases. Generated labels are not ground truth without human validation. Report per-domain performance.

## 7. Statistical requirements

Pre-register primary outcomes and thresholds. Report class prevalence, confidence intervals, effect sizes, and per-domain performance. Use grouped splits by paper/source. Evaluate calibration and abstention, not accuracy alone. Analyze false support, false contradiction, and missing evidence. Publish negative results and annotation disagreements.

## 8. Milestones

| Phase | Window | Deliverable | Exit gate |
|---|---|---|---|
| P0 Baseline audit | Weeks 1–2 | Feature/data/security/CI inventory | Claims tied to artifacts |
| P1 Prior-art | Weeks 3–6 | Claim verification/provenance matrix | Closest systems mapped |
| P2 Ontology/protocol | Weeks 7–10 | Evidence graph and annotation guide | Expert critique |
| P3 Benchmark preparation | Weeks 11–12 | Licensed datasets and leakage-safe splits | Dataset cards complete |
| P4 Baseline replication | Months 4–5 | Citation, claim, and RAG baselines | Reproduced results |
| P5 Context experiments | Months 6–7 | Contradiction and evidence study | Held-out evaluation |
| P6 Reproducibility | Months 8–9 | Manifest and reproduction trials | Independent reproduction |
| P7 Human evaluation | Months 10–11 | Reviewer agreement/usability report | Consent and ethics gates |
| P8 Research output | Month 12 | Report/paper and reproducibility package | Claims supported |

## 9. Security, ethics, and privacy

Apply tenant isolation, least privilege, and access controls. Encrypt sensitive artifacts and restrict access. Never expose API keys, private manuscripts, reviewer identities, or personal data in logs. Respect copyright and database terms; metadata access does not grant redistribution rights for full text. Automated flags must not label papers or researchers fraudulent without human review.

## 10. Falsification criteria

Narrow or reject if existing systems already provide equivalent passage-level/context-aware functionality; passage linking does not outperform citation-only baselines; context modeling does not reduce false contradiction; reviewer agreement is inadequate; manifests add burden without improving reproduction; or full-text access biases evaluation.

## 11. Status vocabulary

Use PLANNED, IMPLEMENTED, TESTED, REPRODUCED, VERIFIED, and BLOCKED. A real DOI does not prove support. A cited summary is not automatically grounded. A manifest is not proof of reproduction.

## 12. References

- SciFact: https://aclanthology.org/2020.emnlp-main.609/
- ALCE: https://arxiv.org/abs/2305.14627
- PaperQA2: https://arxiv.org/abs/2409.13740
- PRISMA 2020: https://www.bmj.com/content/372/bmj.n71
- W3C PROV: https://www.w3.org/TR/prov-overview/
- FAIR: https://www.go-fair.org/fair-principles/
- ACM Artifact Review: https://www.acm.org/publications/policies/artifact-review-and-badging-current
- Crossref: https://www.crossref.org/documentation/
- OpenAlex: https://docs.openalex.org/

**Novelty status: UNVERIFIED.** Claim verification, citation evaluation, RAG grounding, contradiction detection, provenance, and reproducibility infrastructure have substantial prior art.
