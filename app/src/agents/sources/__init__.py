"""agents.sources: everything that reads an outside source.

The registry of sources (ADR 0021) is read here. The adapters that ask a
source, the cache and the evidence store join it (ADR 0022), then the checks
on text a model extracts (ADR 0023) and the baseline counts (ADR 0025).
"""
