# OFES v1.8 Quickstart

Open the real-capability lab:

```powershell
python app.py --ofes-lab
```

The lab uses the current Workspace RAG indexes and configured Weavien AI
Provider. It reports degraded status instead of generating fixture results when
either resource is unavailable.

Run focused tests:

```powershell
python -m pytest -q tests/ofes/test_v18_real_capabilities.py tests/ofes
node --test tests/dynamic_ui_renderer.test.mjs tests/ofes_workbench_renderer.test.mjs
```

The v1.7 rollback artifact remains unchanged as:

`Weavien-2.0-OFES-v1.7-Python-First-flat.zip`

