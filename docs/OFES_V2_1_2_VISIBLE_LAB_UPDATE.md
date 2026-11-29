# Weavien 2.1.2 — Visible OFES Lab Update

## What changed

- Added a dedicated desktop page at `demos/ofes-gui-lab/durable.html`.
- `python app.py --ofes-lab` now opens the visible Durable Autonomy Lab.
- The UI invokes a fixed pywebview host method; the test logic remains in Python.
- Added five isolated experiments:
  1. checkpoint high-water survives store reconstruction;
  2. an older committed checkpoint is rejected after a newer one;
  3. HMAC rejects a modified snapshot even after its plain SHA-256 is recalculated;
  4. incomplete new-format identity metadata is rejected;
  5. four independent OS processes concurrently allocate 40 unique, contiguous sequence numbers.
- All experiments use temporary directories and synthetic data. No user workspace,
  Markdown file, model configuration, or production recovery database is accessed.
- Preserved the previous v1.8 real-capability workbench at `index.html`.

## Bug discovered and fixed

The visible cross-process experiment initially exposed a real initialization race:
concurrent `DurableCheckpointStore` constructors could all execute
`PRAGMA journal_mode=WAL`, producing `sqlite3.OperationalError: database is locked`.

The constructor now reads the current journal mode first and retries a bounded
WAL transition when SQLite reports BUSY/LOCKED. This does not change the
checkpoint protocol; it hardens concurrent first-use initialization.

## Verification

- Visible lab: 5 passed, 0 failed.
- Targeted host bridge + visible lab tests: 3 passed.
- Python source compilation: 6 modified files passed.
- JavaScript syntax check: passed.
- RuntimeServer lab route resolves to `demos/ofes-gui-lab/durable.html`.

The complete OFES regression suite was not fully verified in this packaging
environment. A process-handshake test failed because this environment injects a
Python startup warm-up into child processes; the OFES suite also exceeded the
available execution window. This is recorded as an environment limitation, not
claimed as a product pass. Windows pywebview GUI launch remains to be checked by
the user.

## Launch

```powershell
python app.py --ofes-lab
```
