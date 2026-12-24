# Rakshika — Product Positioning & Differentiators

## Target Audience (Initial Wedge)
- **Cybersecurity & AI Security Researchers** who require privacy, authorized-environment tracking, and prompt-injection safety.
- **Independent Researchers, Indian Universities & Labs** who need a single affordable, self-hosted workspace without vendor lock-in.

## Five Core Differentiators (Why Choose Rakshika)
1. **Unified End-to-End Lifecycle**: Connects `Project -> Source -> Note -> Experiment -> Dataset -> Paper -> Overleaf .zip` inside one workspace instead of splitting work across 5 separate apps.
2. **Privacy-First & Encrypted**: Self-hosted, tenant-isolated, AES-256-GCM encrypted document vault, and local-first RAG search (`external_calls: false`).
3. **Zero Fake Citations & Epistemic Integrity**: Imports verified metadata only from Crossref (DOI) and arXiv; labels every note (`verified_fact`, `source_derived`, `hypothesis`, `suggestion`, `unknown`); `POST /api/v1/research/qa` returns `unknown` when evidence is absent.
4. **Zero Vendor Lock-In & Tier Choice**: Free/local defaults plus optional BYO paid/cloud providers; full workspace export (`GET /api/v1/research/export-all`), BibTeX, RIS, Markdown, LaTeX, Overleaf `.zip`, and SVG charts.
5. **Security-Research Ready**: Prompt-injection screening, `<untrusted_input>` delimiting, human approval gates, output secret redaction, authorized-environment experiment flags, and SHA-256 reproducibility hashes.
