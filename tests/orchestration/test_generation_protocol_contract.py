"""Contract for POST /representations/generate ``protocol.seasonal_selections``.

Each inner list is one seasonal alternative. The research workbench previously
sent a flat ``["JJAS"]``, which this model rejects (HTTP 422), so selecting any
season broke representation generation. The frontend side of this contract is
pinned in ``frontend/src/test/research_workbench_evaluation.test.tsx``.
"""

import pytest
from pydantic import ValidationError

from oceanx.oceanx_engine.representation.generators.protocol import GenerationProtocolRequest


def test_nested_seasonal_selections_are_one_alternative_each():
    req = GenerationProtocolRequest(seasonal_selections=[["JJAS"], ["DJF"]])
    assert req.seasonal_selections == [["JJAS"], ["DJF"]]


def test_flat_seasonal_selections_are_rejected():
    with pytest.raises(ValidationError, match="seasonal_selections"):
        GenerationProtocolRequest(seasonal_selections=["JJAS"])
