# OFES v2.0.3 — Autonomous Recovery

## Boundaries

The recovery subsystem is advisory. It does not restart Elements, assume control of resources, reapply old grants, invoke handlers, or activate relations.

Three distinct responsibilities remain separate:

- **Element lifecycle:** the Element owner/provider restarts or reattaches the implementation; the host reports currently available IDs.
- **Relation lifecycle:** the coordinator validates current public contracts; an explicit actor provides fresh permission grants; activation is a separate action.
- **Resource lifecycle:** unresolved leases are recorded for provider-specific reconciliation. No runtime callback or external cleanup authority can be reconstructed from serialized metadata.

## Added APIs

- `OFESCoordinator.recovery_snapshot()` — metadata-only evidence snapshot.
- `RecoveryJournal.save(path, snapshot)` and `.load(path)` — checksum-protected atomic JSON journal.
- `RecoveryManager.checkpoint(coordinator, path)` — save snapshot.
- `RecoveryManager.create_plan(snapshot, available_element_ids=...)` — classify recovery risks.
- `RecoveryManager.restore_proposals(coordinator, snapshot, available_element_ids=...)` — create new unprivileged relation proposals; skip relations with unreleased resources or missing members.
- `OFESCoordinator.reauthorize_relation(relation_id, authorized_by=..., permissions=...)` — explicit validation and authorization without activation.

## Usage example

```python
from weavien.ofes import RecoveryManager

manager = RecoveryManager()
manager.checkpoint(coordinator, "state/ofes-recovery.json")

# On the next program start, register the currently available Elements first.
snapshot = manager.journal.load("state/ofes-recovery.json")
plan = manager.create_plan(snapshot, available_element_ids=["unit.a", "unit.b"])
print(plan.as_dict())

# Only clean/matched relations can become proposals. This does not activate them.
mapping = manager.restore_proposals(
    restarted_coordinator, snapshot,
    available_element_ids=["unit.a", "unit.b"],
)
for old_id, new_id in mapping.items():
    # User/host must obtain fresh approval; permission names shown here are an example.
    manager.reauthorize(restarted_coordinator, new_id,
                        authorized_by="local-user", permissions=("document.read",))
    # Activation is a separate explicit decision:
    # restarted_coordinator.activate_relation(new_id, authorized=True)
```

The journal intentionally excludes granted permissions, code, callbacks and invocation payloads. Its checksum is for tamper/error detection, **not** cryptographic authentication or trusted user consent. It is not sufficient against a malicious actor who can rewrite both file contents and checksum. The host must secure the journal location and validate the actor's identity.

## Known limitations

1. Restarted Elements' private state remains their own responsibility; this layer does not restore it.
2. Process liveness is supplied by the host. No process supervisor or background monitoring loop was introduced.
3. Unreleased leases require resource-provider reconciliation. They are not automatically deleted, freed or re-created.
4. The log stores only a last checkpoint; it is not a transactional event-sourcing system.
5. It does not provide exactly-once cleanup across a crash or durable cross-process leases.
6. Windows WebView2 GUI and portable packaging have not been tested for this candidate.
