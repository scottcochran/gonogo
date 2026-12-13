"""models: how the app asks Claude, one role at a time (ADR 0011, 0018).

answer.py   what a role gives back, the ways a step fails, and the Model
            that every model step is asked through
roles.py    the roles: their settings, the shape of each answer, and how
            the material for a step is marked as data
claude.py   the one factory, which reads MODEL_PROVIDER, and the Model that
            calls Claude
prompt.py   a role's prompt, from the prompt decision (ADR 0028)
fake.py     a Model that answers from recorded role outputs. Every test
            uses it; no test calls a model (ADR 0040)
"""
