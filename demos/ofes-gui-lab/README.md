# OFES 2.1.2 Durable Autonomy Lab

This desktop lab visibly runs the real Python implementation from
`weavien.ofes.recovery`. It is not a browser-side simulation.

## Launch

From the extracted project root:

```powershell
python app.py --ofes-lab
```

The command opens a dedicated pywebview window. Do not open `durable.html`
directly in a browser: the tests require the trusted Python desktop host.

## Experiments

1. Durable checkpoint high-water survives constructing a new store instance.
2. A previously committed checkpoint is rejected after a newer checkpoint.
3. HMAC detects a modified snapshot even when its ordinary SHA-256 checksum is
   recalculated by the tampering party.
4. Incomplete new-format identity metadata is rejected instead of silently
   downgrading to legacy format.
5. Four independent operating-system processes concurrently allocate 40
   checkpoint sequence numbers with no duplicates or gaps.

All experiments use a fresh temporary directory and synthetic data. They do
not access the user's workspace, Markdown documents, model configuration,
production recovery database, or existing OFES runtime state.

The earlier v1.8 real-capability workbench remains available at
`demos/ofes-gui-lab/index.html` for the existing research/composition workflow.
