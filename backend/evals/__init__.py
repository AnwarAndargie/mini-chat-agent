"""
Agent evals: a golden dataset, deterministic scorers and an optional LLM judge.

    python -m evals.run                       # every case, on the configured provider
    python -m evals.run --case trends-uk      # one case
    python -m evals.run --judge               # add the grounding judge (Claude)

See evals/README.md.
"""
