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


---

## 13. Three-year Cyber Risk Reduction Programme (January 2027–December 2029)

**Project role:** Rakshika is the portfolio's **evidence, research integrity, assurance knowledge, and reproducibility plane**. It supports defenders and researchers by ensuring that security claims, controls, threat reports, datasets, and experiment results are traceable and not overstated. It does not act as a live security sensor or incident-response authority.

### Rakshika work packages
1. **Security claim verification:** decompose threat reports, advisories, vulnerability bulletins, vendor claims, and internal findings into atomic claims; link each claim to exact passages, source version, date, and context.
2. **Advisory and vulnerability intelligence quality:** distinguish affected product/version, exploit status, severity, mitigation, workaround, patch availability, and uncertainty. Detect stale or superseded guidance and preserve provenance.
3. **Control evidence library:** maintain traceable mappings from security controls to authoritative standards, implementation evidence, test method, owner, and review date. A mapping is not proof that a control is implemented.
4. **Incident knowledge integrity:** build timelines and lessons-learned records from approved, redacted incident artifacts; distinguish observed facts, analyst hypotheses, and unverified statements.
5. **Research reproducibility:** manifests for dataset provenance, licenses, splits, repository commits, dependency locks, model versions, parameters, seeds, commands, logs, and result digests.
6. **AI-generated security report auditing:** detect unsupported claims, citation mismatch, overgeneralization, missing caveats, and fabricated references; abstain when source evidence is insufficient.
7. **Source lifecycle:** track corrections, retractions, version changes, advisories superseded by new guidance, and downstream claims requiring re-review.
8. **Privacy and scholarly integrity:** enforce access controls, redaction, data minimization, copyright/licensing rules, audit history, and human review of sensitive or reputational conclusions.

### Three-year milestones

| 2027 Q1–Q2 | Define security evidence ontology, source trust/provenance model, threat-report claim schema, and baseline citation/claim audit. | Traceable evidence schema and annotation guide. |
| 2027 Q3–Q4 | Add passage-level support, affected-version extraction, source versioning, correction tracking, and evidence sufficiency/abstention. | Held-out evaluation and human annotation agreement. |
| 2028 Q1–Q2 | Add control-to-evidence mappings, incident timeline provenance, reproducibility manifests, and security advisory change monitoring. | End-to-end traceability demonstrated on approved sample corpus. |
| 2028 Q3–Q4 | Evaluate contradiction/context reasoning, AI report auditing, privacy/copyright controls, and source update propagation. | Independent reviewer study and error analysis. |
| 2029 Q1–Q2 | Pilot with consenting research/security teams using redacted, licensed material; measure analyst correction effort and stale-claim discovery. | Ethics/privacy review and pilot report. |
| 2029 Q3–Q4 | Independent reproduction, public safe benchmark where licensing allows, governance documentation, and research publication package. | Reproduction package and limitations statement. |

### Success metrics and acceptance criteria

- Claim-to-passage precision/recall; unsupported-claim false acceptance; citation existence vs semantic support kept separate.
- Correct affected-product/version extraction and advisory freshness.
- Stale or superseded guidance detection delay and downstream claim re-review coverage.
- Evidence provenance completeness and source-version traceability.
- Human reviewer agreement, correction time, false contradiction rate, and abstention quality.
- Reproduction-manifest completeness and independently reproduced experiment rate.
- Privacy/copyright violations and sensitive-data exposure: **zero tolerance** in release checks.
- Automated flags must not declare a researcher, organization, or vendor malicious or fraudulent; sensitive conclusions require human review.


### Portfolio-wide defensive capability baseline (all four projects)

The following capabilities are necessary at the **environment/organization level** to reduce common cyber risks. The four repositories may research, validate, and provide evidence for selected capabilities; they cannot substitute for an organization deploying and operating the relevant controls.

| Risk area | Required defensive capabilities | Primary portfolio contribution |
|---|---|---|
| Governance and exposure | Asset ownership, data classification, risk register, security policies, third-party inventory, security contact and escalation | OAS-DI assurance; Rakshika evidence |
| Account takeover and privilege abuse | MFA/passkeys where supported, phishing-resistant authentication for privileged roles, least privilege, separate admin accounts, access reviews, secure recovery, session revocation | OAS-DI control assurance; BIT-DI detection; Raksha AI-tool authorization |
| Known vulnerabilities | Complete asset/software inventory, supported versions, secure configuration, risk-based patching, exposure reduction, verified remediation and exception expiry | OAS-DI assessment/retest; BIT-DI exposure telemetry; Rakshika advisory evidence |
| Malware and ransomware | Endpoint protection/EDR, application control where appropriate, email/web filtering, restricted macros/scripts, segmentation, tested offline/immutable backups, restore drills | BIT-DI detection; OAS-DI control evidence; Rakshika incident knowledge |
| Phishing and social engineering | Email authentication and filtering, phishing-resistant MFA, user reporting path, verified payment/change procedures, role-based awareness | BIT-DI signals; Raksha agent/email-content boundaries; Rakshika evidence |
| Network and service compromise | Secure configuration, segmentation, firewall/egress policy, DNS protections, remote access hardening, exposed-service review, DDoS preparedness with providers | OAS-DI authorized assurance; BIT-DI telemetry |
| Cloud and API abuse | Strong workload identity, short-lived credentials, secrets vault, least-privilege IAM, API authentication/authorization, rate limits, audit logs, configuration review | OAS-DI assurance; BIT-DI cloud/API detection; Raksha tool boundary research |
| Software supply chain | SSDF practices, dependency inventory/SBOM, dependency and secret scanning, signed artifacts, protected CI/CD, reproducible builds where feasible, supplier risk review | OAS-DI provenance; Raksha model/dependency integrity; Rakshika reproducibility |
| Data leakage and privacy | Data classification, encryption in transit/at rest, key management, DLP proportionate to risk, minimization, retention/deletion, tenant isolation | Raksha data boundary research; OAS-DI evidence controls; Rakshika audit |
| Insider and misuse risks | Joiner/mover/leaver controls, least privilege, separation of duties, monitored privileged activity, fair and privacy-preserving review | OAS-DI authorization; BIT-DI anomaly context; Rakshika evidence |
| AI systems and agents | Untrusted-input boundaries, deterministic tool authorization, retrieval provenance, output validation, model/artifact integrity, data-loss controls, human approval for consequential actions | Raksha primary; OAS-DI authorization assurance; BIT-DI monitoring; Rakshika claim audit |
| Incident response and recovery | Named incident roles, contact tree, evidence preservation, playbooks, legal/regulatory escalation, tested restoration, lessons learned | BIT-DI detection; OAS-DI evidence; Rakshika timeline; Raksha AI incident logs |
| IoT/OT/critical systems | Accurate asset inventory, segmentation, controlled remote access, vendor patch process, configuration backups, passive monitoring, safety and availability review | BIT-DI passive telemetry; OAS-DI scoped assurance |

### 36-month execution sequence and cross-project gates

| Period | Portfolio objective | Required exit evidence |
|---|---|---|
| 2027 — Establish trustworthy foundations | Baseline repository and threat-model audits; define shared taxonomy and data contracts; map controls to NIST CSF 2.0; set privacy, authorization, secure development, evidence, and dataset governance; reproduce existing baselines before proposing new claims. | Baseline report; asset/data inventories for each lab; threat models; protocol preregistration; source/licence records; reproducible baseline runs. |
| 2028 — Validate defensive effectiveness | Conduct controlled experiments, ablations, cross-environment and temporal holdouts; integrate only through documented interfaces; evaluate false positives, usability, latency, privacy, resilience, and operational cost. | Held-out evaluation; failure analysis; threat-model updates; independent code/security review; no unresolved critical safety or authorization defects. |
| 2029 — Independent validation and carefully scoped pilots | Run pilots only with written authorization and consenting owners; compare against a pre-defined baseline; test recovery and incident workflows; obtain independent reproduction and publish negative as well as positive results. | Signed scope/consent; privacy and safety review; pilot report; independent reproduction; limitations, residual risk, maintenance and disclosure plans. |

### Portfolio interfaces and non-duplication rules

- **OAS-DI →** owns assessment authorization, scope enforcement, control assurance, remediation verification, and evidence integrity.
- **Raksha →** owns AI-agent input trust, tool authorization, memory/RAG security, and model/runtime security evaluation.
- **BIT-DI →** owns defensive event telemetry, detection/correlation, threat intelligence, alert quality, and investigation support.
- **Rakshika →** owns source/claim provenance, advisory and research evidence validation, reproducibility, and audit of security claims.
- Shared schemas must be versioned and documented. A project may consume another project's output only through an explicit, authenticated, least-privilege interface with provenance.
- No model-generated score alone may trigger destructive containment, account suspension, data deletion, or other high-impact actions. Require authorized human approval, rollback, and audit.
- No live third-party scanning, exploitation, credential testing, or production changes without explicit written authorization and a bounded scope. Prefer synthetic data, public licensed datasets, and isolated labs.
- Keep planned, implemented, tested, independently reproduced, and verified states separate. A roadmap entry is not evidence of implementation.

### Measurement framework: prove risk reduction, not feature count

Before each experiment or pilot, define the population, observation window, denominator, baseline, primary outcome, exclusions, confidence interval method, and stopping rule. Use matched or stratified comparisons where possible; account for changes in exposure, asset count, user population, and telemetry coverage. Report negative results and uncertainty.

Track a balanced set of indicators:
- **Exposure:** unknown assets, externally exposed services, unsupported software, overdue critical vulnerabilities, expired exceptions.
- **Identity:** MFA coverage, privileged-account separation, stale accounts, excessive permissions, revocation time.
- **Detection:** telemetry coverage, event loss, detection delay, incident precision/recall, false alerts per host-day, calibration.
- **Response:** time to triage/contain/recover, playbook completion, evidence completeness, escalation timeliness.
- **Resilience:** backup coverage, restore-test success, recovery time objective (RTO) and recovery point objective (RPO) achievement.
- **Software/AI supply chain:** dependency inventory coverage, secret findings resolved, signed-artifact verification, tool authorization failures.
- **Human and governance:** reporting uptake, approval comprehension, control ownership, overdue corrective actions.
- **Research validity:** independent reproduction rate, dataset leakage checks, annotation agreement, confidence intervals, and unresolved limitations.

Targets must be set only after a measured baseline and risk assessment. Do not promise a universal percentage reduction in attacks: attack volume is influenced by external actors, sector, exposure, and reporting. Prefer demonstrable reductions in preventable control gaps, unauthorized actions, time-to-detect/respond, recovery time, and validated residual risk.

### India-specific operational and legal review

For any India-based organizational pilot, confirm current CERT-In directions, applicable incident-reporting obligations, log-retention and time-synchronization requirements, privacy/data-protection obligations, sectoral rules, contracts, and disclosure duties with qualified legal/compliance owners. The CERT-In Directions dated 28 April 2022 include specified incident reporting and ICT-log requirements; applicability and current interpretation must be checked for the actual entity and incident. This roadmap is not legal advice and does not replace an organization's incident-response or regulatory process.

### Core standards and primary references

- NIST Cybersecurity Framework 2.0: https://www.nist.gov/cyberframework and https://nvlpubs.nist.gov/nistpubs/CSWP/NIST.CSWP.29.pdf
- CISA Cross-Sector Cybersecurity Performance Goals: https://www.cisa.gov/cross-sector-cybersecurity-performance-goals
- NIST Secure Software Development Framework (SP 800-218): https://csrc.nist.gov/pubs/sp/800/218/final
- NIST Incident Response Recommendations (SP 800-61 Rev. 3): https://csrc.nist.gov/pubs/sp/800/61/r3/final
- CERT-In Directions (28 April 2022): https://www.cert-in.org.in/PDF/CERT-In_Directions_70B_28.04.2022.pdf
- MITRE ATT&CK: https://attack.mitre.org/
- OWASP Top 10 and OWASP GenAI Security Project: https://owasp.org/www-project-top-ten/ and https://genai.owasp.org/
- NIST AI Risk Management Framework: https://www.nist.gov/itl/ai-risk-management-framework

**Programme status: PLANNED.** Adding this plan to a repository does not mean controls have been deployed, attacks have been reduced, experiments have passed, or the projects are production-ready.
