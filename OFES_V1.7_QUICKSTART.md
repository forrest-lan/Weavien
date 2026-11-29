# OFES v1.7 Quickstart

Run the deterministic Python-first acceptance flow:

```powershell
python -c "from weavien.ofes.workbench import build_deterministic_workbench as b; w=b(); print(w.action('execute', {'topic':'OFES'})['execution']['outputs']['unit.summary'])"
```

Run the focused test suites:

```powershell
python -m pytest -q tests/ofes tests/test_ofes_host_bridge.py
node --test tests/dynamic_ui_renderer.test.mjs tests/ofes_workbench_renderer.test.mjs
```

The pywebview surface uses two existing-host endpoints:

- `pywebview.api.ofes_presentation()`
- `pywebview.api.ofes_action(action, payload)`

The returned `presentation` object is the only input to
`mountOFESWorkbench()`. JavaScript must not discover units, activate relations,
or choose execution order.

Open the visual acceptance lab with:

```powershell
python app.py --ofes-lab
```
