---
name: idea-check
description: Check whether a proposed experiment, a result, or a sequence of stages advances an existing idea's final objective. Use when choosing the next test or when the scientific value of the current direction is unclear.
---

# Check an experiment against its idea

Invoke with an idea slug or an `@exp/<slug>/…` address and the test, stage or next step in question.

Answer in the conversation. The standalone check is read-only, including logs and directories. When used within an authorized design or results write, include its judgment in that report.

1. Resolve the idea and `@exp/<slug>/` using the [idea workflow](../../docs/idea-data-archive.md#start-or-resume-implementation). Read the dated objective, completion criterion, current stage milestone, relevant index rows and the selected design or results. Cite the objective and report/section used. Distinguish original observations inspected this turn from values quoted from a historical report. A missing archive need only limit a judgment that depends on its contents.
2. Trace the proposed or observed quantity to a milestone and then to the final criterion. State what the team would decide if the test supported the prediction, contradicted it, or remained inconclusive. For completed work use the actual result and its uncertainty. For a sequence, identify the first step where this chain breaks and any repeated test that adds no discriminating evidence.
3. Give a verdict in ordinary language: **direct contribution**, **enabling prerequisite**, **off goal**, or **insufficient evidence**. Justify a prerequisite by naming the later test that depends on it and what observation makes that test interpretable. Recognize a well-controlled negative result that rules out a route. An improved proxy or successful run alone cannot establish the final criterion. If the goal itself is vague, quote what is recoverable and ask for the one missing criterion needed to judge alignment.
4. Return the decision (continue, redesign, defer, or stop this line), the evidence behind it, and the smallest next test or missing input that could change it. If every plausible outcome would leave the next decision unchanged, explain what could make the experiment discriminating. Where findings suggest a new final objective, offer it as a dated revision for the user to choose. Never silently redefine success to fit an observation.
