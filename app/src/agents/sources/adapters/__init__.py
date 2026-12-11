"""adapters: one module for each access pattern, not for each source (ADR 0022).

An adapter knows a protocol. The registry entry supplies the address, the
parameters and the mapping, so most sources of a known pattern need no code.
"""
