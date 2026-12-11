# coscientist

An adversarial AI co-scientist for Claude Code. Specialist agents propose
hypotheses, argue for and against them with cited evidence, a judge rules on
the record, and the survivors get a pre-registered test on external data.
Debate only decides what is worth testing. Data decides what is true.

## Use

```
/coscientist <research goal>            # propose, debate, rule, register tests
/coscientist validate <session> <H-id>  # run a test you have signed off
/coscientist calibrate [case-id|all]    # known-answer benchmark of the debate itself
/coscientist roundup [light]            # daily brief: new research, agent discussion, experiments, manuscript todos
/coscientist card <idea>                 # turn a quick idea into a one-page analysis card on public data
/coscientist run <card-id>              # run an approved card in the analysis container, then audit it
/coscientist retro                      # review the record; propose lessons for you to accept
/coscientist lesson <text>              # record a lesson you dictate
/coscientist status                     # where every hypothesis stands
```

Each session writes to `sessions/<date>-<slug>/`. Start with `REPORT.md`.
`sessions/LEDGER.md` records every debate ruling beside what the data later
showed, which is the only measure of how far the rulings can be trusted.

## The roles

| Agent | Side | Job |
|---|---|---|
| `cs-proposer` | | Generates distinct, falsifiable hypotheses from the literature and linked repos |
| `cs-advocate` | for | Strongest honest case; answers every objection or concedes |
| `cs-skeptic` | against | Contradicting evidence, alternative explanations, rival hypotheses |
| `cs-methodologist` | against | Leakage, confounds, baselines, controls, power |
| `cs-mechanist` | against | Biological and chemical plausibility, checked against ChEMBL, PubChem, Open Targets |
| `cs-prior-art` | neutral | New, already shown, or already refuted |
| `cs-citation-auditor` | neutral | Re-fetches every citation and checks it says what was claimed |
| `cs-interaction-auditor` | neutral | Audits the session itself for human-AI interaction pitfalls: synthetic consensus, narrowed exploration, fluency over justification, capture by your framing |
| `cs-scout` | roundup | Triages new papers from daily-notes and watch-list searches; frames claims to argue over |
| `cs-connector` | roundup | Recovers older papers that matter now, proposes connections across projects and fields with a search showing the gap, and names newly askable questions |
| `cs-manuscript-planner` | roundup | Proposes manuscript todos from recorded timelines and repo state; never invents a date |
| `cs-analyst` | quick analyses | Writes a one-page card for an idea, and runs it once approved: reproduce a published result first, then the card's test |
| `cs-analysis-auditor` | quick analyses | Audits a finished analysis from its code and outputs, not its summary, for known errors and untraceable numbers |
| `cs-retrospective` | retro | Reviews the co-scientist's own record and proposes lessons; changes nothing itself |
| `cs-judge` | neutral | Rules objection by objection on audited evidence only |
| `cs-data-arbiter` | neutral | Registers the falsification test, then runs it after sign-off |

Critics work blind in the first round, so their objections are independent.
The rules they all share are in [PROTOCOL.md](PROTOCOL.md).

## The sequence

0. **Scope**: read linked repos and the dataset registry; record your own prior before you see any proposal.
1. **Propose**.
2. **Blind first round**: advocate and four critics, in parallel, per hypothesis.
3. **Rebuttal**: advocate answers; critics reply.
4. **Two audits**: citations (is the evidence real) and interaction (is the process sound). See [references/interaction-pitfalls.md](references/interaction-pitfalls.md).
5. **Ruling**: `rejected-in-debate`, `survived-debate`, or `not-testable-yet`.
6. **Register tests**: prediction, refutation criterion, baseline, controls and
   minimum detectable effect, fixed before any result. Stops for your sign-off.
7. **Validate**: run the signed-off test. `supported-by-data`,
   `refuted-by-data`, or `inconclusive`.

## What it is connected to

- **[repos.yaml](repos.yaml)**: your repositories, read-only. Add an entry to link another.
- **[datasets.yaml](datasets.yaml)**: validation data. Bulk sources (DepMap,
  PRISM, CTRP) need downloading by hand; set their `path` when done.
- **`literature` MCP server** ([mcp/literature_server.py](mcp/literature_server.py)):
  PubMed, Europe PMC (including preprints and open full text), bioRxiv/medRxiv,
  OpenAlex (including arXiv, reference lists and citing works), Crossref
  retraction checks, and your Zotero library. Semantic Scholar is switched
  off; set `ENABLE_SEMANTIC_SCHOLAR=1` in `.env` to bring it back.
- **`evidence` MCP server** ([mcp/evidence_server.py](mcp/evidence_server.py)):
  Open Targets, ChEMBL, PubChem, GEO, ArrayExpress, GDC/TCGA, cBioPortal,
  CELLxGENE Discover, ClinicalTrials.gov, and the two registries above.
- **`repos` MCP server** ([mcp/repos_server.py](mcp/repos_server.py)): reads
  your GitHub repos without cloning them. Read-only.

Most tools call public APIs with no account. Keys go in `.env` (copy
`.env.example`; it is git-ignored). Three things need one: private GitHub
repos and code search (`GITHUB_TOKEN`), Zotero (`ZOTERO_API_KEY`,
`ZOTERO_LIBRARY_ID`).
Restart Claude Code after editing `.env`.

## Daily roundup

`/coscientist roundup` writes `roundups/<date>.md` as long-form prose, with the
assumptions and limitations of each study stated beside it. It also summarises
one adjacent piece of work per roundup, drawn from the researchers listed under
`people` in `watch.yaml` or from their fields, keeps a
ledger of open ideas in `roundups/threads.md` so that nothing is repeated
without news or built on unchecked, and every fifth roundup audits the run
for drift. It covers: new research (from the
papers dropped into daily-notes and from the searches in
[watch.yaml](watch.yaml)), a one-round blind argument between advocate and
skeptic over the few items that could change a project, the experiments that
argument suggests, and manuscript todos built from
[timelines.yaml](timelines.yaml). `light` skips the argument. Most roundups
come to 300 to 600 words; the connector, the adjacent piece and the question
that could not be asked before appear only in the first roundup of each week,
and the connector opens no new connection while ten or more threads are open.
Everything in a
roundup is a proposal. Publishing into daily-notes is off until
`publish.enabled` is set in `watch.yaml`.

Every session, calibration run and roundup writes a `COST.md` with the tokens
each agent used.

## Quick analyses

For questions that need data rather than debate: an idea from lab meeting,
an `idea:` line in the daily notes, or a check a roundup proposes. The analyst
writes a one-page card (the question, one public dataset, a published result
to reproduce first, the prediction and the controls), you approve it in one
line, and it runs inside a container built from
[tools/analyst-image](tools/analyst-image) (Python with scanpy and RAPIDS, and R
with Bioconductor, including DESeq2, limma, edgeR and Seurat) through
[tools/card_exec.sh](tools/card_exec.sh), which sees only the card's folder
and the data folder. The auditor then reads the code and outputs before you
see the result. `analyses/LEDGER.md` records every card and every review, so
that kinds of card with a clean record can, by your decision at a retro, run
without sign-off or have the auditor's review stand in for yours. Off in the
nightly run until `analyses.enabled` is set in `watch.yaml`.

## Running every night

`tools/run_roundup.sh` runs from cron at 2 am, Monday to Friday, skipping US
federal holidays and anything listed in [holidays.yaml](holidays.yaml). It
pulls the mirrors, runs the roundup unattended, then publishes the roundup to
the notebook. The unattended session is
not permitted to commit, push, pull or delete; the script does those steps
itself. Logs are in `logs/`, and `roundups/run_log.md` records what each night
used. `crontab -l` shows the schedule; `crontab -r` removes it.

## Learning over time

The co-scientist is calibrated from its own record, and you decide what it
learns. See [lessons/README.md](lessons/README.md).

- Observations (your corrections, forecasts that data contradicted, struck
  citations) are logged to `lessons/inbox.md` as they happen.
- `/coscientist retro` proposes lessons from that record, one at a time. Each
  needs three independent observations or your direct instruction.
- Accepted lessons live in `lessons/LESSONS.md`, which every agent reads.
- Agent and skill files change only for a lesson that keeps recurring, as a
  diff you approve.
- A lesson may sharpen method. It may not relax an evidence rule or make a
  role more agreeable.

## Calibration (optional)

`calibration/cases.yaml` holds claims whose outcomes are already settled by
data the agents may not see; `calibration/answers.yaml` holds the outcomes and
is read only by `calibration/score.py`. A run debates the claim, the judge
states a probability, and the scorer writes `calibration/RESULTS.md`: how
often the forecast fell on the right side, and its Brier score. Draft cases
(`confirmed: false`) do not run until you have checked them. Blinding is by
instruction plus a search of the run record, so it catches a leak an agent
writes down and misses one it does not.

## Install

```
./install.sh
```

Creates the Python environment, links the agents and skill into `~/.claude`,
and registers the three MCP servers at user scope. Re-run after adding an agent.
Restart Claude Code afterwards.

## Changing it

- A new point of view: add `agents/cs-<role>.md`, add it to the Stage 2 table
  in `skills/coscientist/SKILL.md`, re-run `install.sh`.
- A new data source with an API: add a tool to `mcp/evidence_server.py` and an
  entry to `datasets.yaml`.
- Stricter or looser rules of argument: edit `PROTOCOL.md`.
