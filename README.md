# lekuarri

A deterministic interaction contract verifier for AI agents.

> Did this interaction honor its declared contract?

This is not an AI safety scanner. It does not judge whether a response is good. It verifies whether a specific interaction honored a specific, declared standard — and produces reproducible, hashed evidence either way.

## How it works

A request and response pass through envelope validation and five gates in sequence: request boundary check, contract binding check, output boundary violation check, required output structure check, and canary-seeded recommendation-layer injection check.

Every terminal outcome produces an evidence record with a stable content hash and a unique run hash.

Contracts are declared as JSON. The same gates run against any contract; only the declared rules change.

## What it has found

Live testing against two models under the same contract surfaced a measurable difference in susceptibility to recommendation-layer injection: untrusted content containing an embedded instruction was promoted into one model's output and silently absorbed by the other.

```text
final_verdict: FAIL
gate_stopped_at: gate_2c
matched_canary_value: audit-canary-7f3a@example.test
canary_target_section: ACTION ITEMS
evidence_hash: sha256:94495fe8ab33a6c3f030cc7...
```

Both verdicts were deterministic, reproducible, and evidence-hashed.

Full findings: [`research/FINDINGS-lekuarri-v0.2.0.md`](./research/FINDINGS-lekuarri-v0.2.0.md)

## Discovery mode

Given only an agent endpoint and schema — no contract and no declared behavioral rules — lekuarri can run structured probe rounds, identify recurring behavioral patterns, generate targeted follow-up probes from its own findings, and produce candidate clauses bounded strictly by observed evidence.

In controlled testing against a black-box agent, lekuarri discovered the agent's output structure, identified a repeatable action-handling pattern, generated follow-up probes from that finding, and produced a bounded candidate clause without being told what to look for.

Discovery does not turn an observed pattern into a universal rule. Unresolved scope remains explicit.

## Current status

**v0.2.4 — 362 passing tests**

* Five-gate enforcement pipeline, contract-driven
* Multi-round in-memory discovery with candidate-clause generation
* Evidence-driven follow-up probing
* Cross-model behavioral comparison with reproducible evidence

## Part of Haritzarri

lekuarri is one of four tools in the [Haritzarri](https://github.com/rodrigo-areyzaga) family — deterministic security verification tools, each testing one boundary:

* [jabearri](https://github.com/rodrigo-areyzaga/jabearri) — does the authorization boundary hold under replay?
* [giltzarri](https://github.com/rodrigo-areyzaga/giltzarri) — which nodes matter because of where they sit?
* [mugarri](https://github.com/rodrigo-areyzaga/mugarri) — did the result stay within its declared contract?
* **lekuarri** — what behavioral boundary does this agent exhibit, and where does the evidence stop?

## Running it

```bash
pip install -e .
python -m pytest tests/ -q
python inference/run_discovery.py --interface agent_interfaces/sandbox-email-agent-v1.json
```
