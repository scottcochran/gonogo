"""graph: the assessment graph, a fixed pipeline of stages (ADR 0018).

  state.py      what a run carries from stage to stage, all of it JSON
  services.py   what the stages are given: policy, the model, the sources,
                the clock, and what the briefing must say about the run
  phrases.py    the fixed phrases that start the emergency path in code
  plan.py       from intake's answer to a confirmed plan, and the questions
                the user is asked on the way
  facts.py      what code reports to policy: sources, ways out, check-ins
  checks.py     the checks code makes on a briefing before release
  briefing.py   the briefing, packaged and checked against its schema
  stages.py     the stages themselves
  build.py      the graph: stages joined in order, with a checkpointer

The order is code, not a model's choice. Policy decides; the model turns a
request into a plan and explains a verdict; code does the rest.
"""
