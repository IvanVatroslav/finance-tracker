---
name: council
description: >-
  Pressure-test a decision with real stakes before it is made: five advisors
  with five reasoning methods answer in parallel, review each other anonymously,
  a Devil's Advocate attacks the emerging consensus, and a chairman gives one
  verdict. Use when a design, architecture or plan choice is close, costly to
  reverse, or about to be put to the human (contract intake). Not for questions
  with one right answer.
---
# Council

One model asked once gives the answer its framing expects. Five lenses with five different
reasoning methods, an anonymous review and one dedicated attack on the consensus give a
decision the disagreement it needs before a human signs it. Trimmed from
[ngmeyer/council-review](https://github.com/ngmeyer/council-review) (MIT, on Karpathy's LLM
Council); the reasons are in [ADR 0097](../../decisions/0097-second-batch-borrowed.md).

## When

- A fork with real stakes: an architecture or data-model choice, a hard-to-reverse change, a
  plan whose first step decides the rest.
- Before a decision is put to the human (`contract-lifecycle` step 2): convene first, then ask.
- Not for a question with one right answer, a trivial choice, or a known artifact to review
  (that is `code-audit`). A council costs about twelve subagent calls; spend them on a fork.

## Frame

Read what the decision touches (README, the always-on file, the recent log, the files named),
then restate the question neutrally: the decision, the context, what it costs to get wrong.
No opinion, no steer. Too vague to frame: ask the human one clarifying question first.

## The five advisors

| Advisor | Reasoning method | Catches |
|---|---|---|
| Contrarian | Inversion: assume it shipped and failed, trace back to the cause | the gap skipped while excited |
| First Principles | Decomposition: the atomic claims and assumptions, each challenged | the wrong variable optimised |
| Expansionist | Analogy: what an adjacent domain did differently | thinking too small |
| Outsider | Naive questioning: every point that needs insider knowledge | the curse of knowledge |
| Executor | Dependency graphing plus a base rate: what blocks what, how similar efforts went | a plan with no first step |

Five subagents, one message, the same model family (Claude Code: five `Agent` calls at
once; sequential runs let one answer bleed into the next). A tool without subagents cannot
convene a council: say so and answer the question yourself. Every advisor prompt carries the
framed question, its method with the one-line instruction above, and this line, word for word:

> Do not defer to the answer the framing seems to expect. Reason from your method to wherever
> it leads; if that is against the apparent expected answer, say so plainly.

150 to 300 words each, no preamble, specific files, steps or risks, one strongest
recommendation at the end.

## Anonymous review

Shuffle the five answers and label them A to E (the Contrarian is not always A). Five
reviewers, in parallel, each see all five and answer four questions in under 150 words:

1. Which is strongest, and why? (one sentence)
2. Which has the biggest blind spot, and what is it missing? (one sentence)
3. What did all five miss?
4. Where they agree, is the agreement genuine, or conformity to a shared framing?

## The Devil's Advocate

State the emerging consensus in one sentence. One subagent on a strong model makes the
strongest case that it is wrong: not risks, a mistake. It gives the concrete scenario where
the answer fails badly, and the evidence the council would need to abandon it, present or
assumed. 200 words, ending with the one point that, unrebutted, changes the verdict. No emerging answer yet: note it and skip to the verdict. Never skip this step to
save a call; a contrarian at the start is not an attack on the converged answer.

## The verdict

The chairman (the best model available) gets everything: the question, the five answers
with names and methods, the five reviews, the attack. It must rebut or concede the Devil's
Advocate's one point before it recommends; a conceded point changes the verdict. Quality of
reasoning beats the vote count: one advisor with a real flaw outranks four who missed it.

Output in chat, Markdown, these six sections and nothing else, no file unless the human asks:

```
## Council verdict: <topic, five words at most>
### Where the council agrees
### Where the council clashes      (each clash: a value tension, or an error catch, named)
### Blind spots                    (what only the review caught)
### Devil's Advocate and the answer (the attack, then the rebuttal or the concession)
### Recommendation                 (one answer with its reasoning; never "it depends")
### Do this first                  (one step, not a list)
```

## Dropped from the source, and why

The jury of three chairmen, the adaptive rounds, the diversity statistic and every flag:
each adds calls for a signal the human reads better from the clash and the attack. A second
opinion from another model family is the human's to seek.

## Related

`contract-lifecycle` (its intake convenes a council before a real-stakes fork is asked),
`agent-behavior` (ask before deciding: the council informs the question, the human still
decides), `code-audit` (a known artifact is reviewed, not councilled), `verify-not-assume`
(advisors cite files and steps, never impressions).
