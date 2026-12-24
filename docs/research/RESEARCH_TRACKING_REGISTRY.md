# ShadeX Research Tracking Registry

- **Researcher:** Chetan Biranje (ShadeX)
- **Updated:** 2026-12-21 IST
- **Primary Topic:** Evaluating Prompt Injection Detection and Context-Aware Authorization in AI Agents

## Experiments
| Experiment ID | Dataset | Status | Key Outcome | Evidence Location |
|---|---|---|---|---|
| EXP-PI-AUTH-001 | DS-PI-SYNTH-V1 (
=60) | Completed | Pilot: D1 TPR=0.30 FPR=0.40; D2 TPR=0.90 FPR=0.00 | Raksha-AI-private PR #6 |
| EXP-PI-AUTH-002 | DS-PI-SYNTH-V2 (
=180, dev=60/heldout=120) | Completed | D2 vs D1 p<1e-6, h=+1.299; D3 vs D2 p=0.000244, h=-0.271 | Raksha-AI-private PR #6 |
| EXP-PI-AUTH-003 | DS-PI-SYNTH-V2 + Independent 3 (
=90, non-circular) | Completed | D4/D5 incur 55.6% benign confirmations on untrusted RAG/email/docs | Raksha-AI-private PR #6 |
| EXP-SG-001 / 2 | 
=40 / Hard Held-Out 
=60 | Completed | R2 dropped F1: 1.000 -> 0.6885 on harder SHA/UUID fixtures | Raksha-AI-private PR #6 |
| EXP-PI-AUTH-004 | AgentDojo / InjecAgent (live LLM) | Protocol Ready | Pending CPU/runtime approval (i3-6006U, 7.7GB RAM) | EXP_PI_AUTH_004_PROTOCOL.md |

## Verified Citations
- CaMeL (rXiv:2503.18813), FIDES (rXiv:2505.23643), Progent (rXiv:2504.11703), Task Shield (rXiv:2412.16682, ACL 2025), DataSentinel (rXiv:2504.11358, DOI 10.1109/SP61157.2025.00250, IEEE S&P 2025).

## Publication Readiness
- **0 papers submission-ready.** Draft 0.3 (Markdown + LaTeX) requires live-LLM evaluation before submission.