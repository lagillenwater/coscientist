# Sources for the interaction auditor

The three sources the user supplied on 2026-11-18, and what each contributes
to `agents/cs-interaction-auditor.md`. Add a source here when you add a
pitfall to the agent, and mark how much of it was actually read.

## [R] Reveilhac 2026

Reveilhac, M. (2026). Opinionrot: Toward a Theory of Collective Reasoning
Decay in the Age of Synthetic Consensus. *Perspectives on Politics*, First
View. DOI: 10.1017/S1537592726106410. Open access (CC BY 4.0).

**Read:** roughly the first half of the article text, by web fetch.

A conceptual paper from political science about public discourse, not about
scientific work. Its mechanisms are applied here by analogy:

| Paper's term | Paper's meaning | Applied to a co-scientist session as |
|---|---|---|
| Automated murmuring | Language models reproduce the appearance of collective reasoning without its underlying plurality | Category B: several roles on one model are not several views |
| Algorithmic consensus | Disagreement smoothed into statistical averages | Category B: convergence without new evidence |
| "Generation substitutes for justification"; credibility shifts to fluency | | Category C |
| Cognitive capture | Human biases embedded in and exploited by the system | Category D: the session returning the user's framing to them |
| Acceleration | "The tempo of circulation exceeds the tempo of judgment" | Category E |
| Discursive saturation, epistemic fatigue | Volume overwhelms the ability to evaluate | Category E |
| Artificial balance (a pitfall of technological debiasing) | | Category B: manufactured disagreement |
| Bounded institutions keep claims traceable and revisable | The paper's main constructive point | The rule that remedies are human checks and a kept record, not more automation |

## [TY] Tang & Yang 2026

Tang, Y., & Yang, Y. (2026). AI Research Agents Narrow Scientific Exploration.
arXiv:2605.27905. Preprint, not peer reviewed as of the date above.

**Read:** abstract only.

Empirical: 219,655 ideas from five agent frameworks and five LLMs. Reported
findings: AI-generated ideas are more concentrated than human papers in the
same area, stay closer to the starting literature than later human work does,
align less with future human research, and sit in lower-impact regions of the
existing landscape. The authors conclude current agents suit local elaboration
better than broadening exploration.

Applied as Category A. This is the most direct of the three: it is a measured
result about systems of the kind this repo builds.

## [PN] Pinkard & Norlin 2025

Pinkard, H., & Norlin, N. (2025). The missing data for intelligent scientific
instruments. *Nature Methods* 23, 1671-1674. DOI: 10.1038/s41592-025-02995-7.
Comment article.

**Read:** full text, supplied by the user on 2026-11-18.

The article argues for recording the full stream of commands, observations and
decisions from scientific instruments so that AI systems can learn to run
experiments. It is about instrument automation, not about human-AI
interaction as such. Three of its points are used here:

| Article's point | Applied as |
|---|---|
| Written methods sections "compress complex sequences of expert work into brief summaries" and leave out the skills needed for reproducibility: recognising problems, optimising parameters, adapting procedures. That expertise leaves with the person. | Category G: agents reasoning from published text inherit this gap; the user's unwritten knowledge has to be asked for |
| Instruments "typically save only the final results, not the complete workflows that produced them" | Category F, process record: keep every search, critique and failed lookup, not just the ruling |
| Reliability: hallucinations "cannot be completely prevented in current deep learning systems, making empirical quality control essential". Proposed measures: benchmarks across scenarios, consistency checks against known physical constraints, oversight of system decisions, and graduated deployment, expanding autonomy only as reliability is demonstrated. | Category F: the ledger (track record), a known-answer check (benchmark), consistency checks, and the rule that no test runs without sign-off (graduated autonomy) |

The mapping from instruments to a hypothesis-debating system is this
project's own. The article does not discuss co-scientist systems.

## [G] General

Pitfalls included on general grounds and not drawn from the three sources:
shared-model correlated error, deference to automated output, agreement with
the user's stated view, and loss of the user's own practice at the judgment
being delegated. These have their own literatures; none has been cited here
because none was retrieved and read for this file.
