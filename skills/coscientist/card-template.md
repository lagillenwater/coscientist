# Card: <short title>

id: <YYYY-MM-DD-slug>
source: <where the idea came from: "idea:" line in daily-notes/<date>.md, quoted exactly | roundup <date> | conversation <date>>
class: <cpu-small | gpu | large>   (cpu-small: CPU only, data under the per-card cap, under about two hours)
status: <draft | awaiting sign-off | approved <date> by user | approved <date> by standing rule for <class> | rejected <date> | done <date>>

## The question
One or two sentences in plain words, as the user would put it.

## Data
Each dataset: accession, release or version, the exact files, size on disk,
terms of use, and where it will be put (`/data/<accession>/`). The paper the
data come from, with its DOI. Analyses already published on these data that
bear on the question, so nothing is redone by accident.

## Reproduce first
One headline number or figure from the source paper that the pipeline must
reproduce before anything new is done: the value the paper reports, where
(figure, table, page), and how close counts as reproduced. If nothing in the
paper can be reproduced from the public files, say why, and name the planted
effect that will stand in for it.

## Prediction
What is expected: the quantity, its direction, and the threshold that counts
as a pass, fixed now. The result that would count against it, and the result
that would be inconclusive. If the idea is exploratory and has no prediction,
write "exploratory: no prediction", and every result will be labelled so.

## Method
The steps in order, the statistic, the unit of independence, the baseline the
result must beat, and a negative control where it must find nothing. The
software and the image tag it runs in.

## Compute
CPU or GPU, expected peak memory, expected run time, and, if GPU, why it is
worth it.

## What this cannot show
The parts of the question this data and this design cannot reach.

## Sign-off
Type `yes`, `no`, or what to change, after the arrow.

> Approve:
