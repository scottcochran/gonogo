"""agents: the langchain-cloud application.

It turns a plan into a risk briefing (ADR 0016). One image, built from app/,
runs it as the api or as the worker (ADR 0009).

The package holds no prompt text and no thresholds: policy has them (ADR
0026). It holds no second description of a document either: the contracts are
the JSON Schemas in app/schemas and schema/.
"""
