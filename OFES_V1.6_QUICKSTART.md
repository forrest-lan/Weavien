# OFES v1.6 Python Core Quickstart

The Python composition engine is in `weavien/ofes/composition_engine.py`.

Run focused tests from the project root:

```powershell
python -m pytest -q tests/ofes/test_composition_engine.py
python -m pytest -q tests/ofes
```

API outline:

```python
from weavien.ofes import CompositionEngine

engine = CompositionEngine(coordinator, local_endpoints)
order = engine.topology()
result = engine.execute(
    operation_by_element={
        "unit.knowledge": "knowledge.search",
        "unit.analysis": "analysis.summarize",
        "unit.summary": "summary.format",
    },
    initial_inputs={"unit.knowledge": {"query": "OFES"}},
)
```

Relations must already be active and authorized through `OFESCoordinator`. The engine only executes active relations and invokes endpoints through `LocalEndpointDirectory`.
