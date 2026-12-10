"""Market advisory (ADR-0008, Proposed): turns a public FairPriceBand into a *suggestion*.

Hard rule: nothing in this package reads the reservation price. Advice is consumed only as a
suggestion; ``validate_terms`` in the policy layer remains the final gate on every proposal.
"""

from .advice import Advice, advise

__all__ = ["Advice", "advise"]
