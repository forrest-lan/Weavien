# OFES v2.1.2 Known Issues and Rollback

## Known limits

1. Durable checkpoint and HMAC support are opt-in APIs; the Weavien GUI/Host has not yet
   wired them into its default startup lifecycle.
2. SQLite/WAL is suitable for a protected local recovery domain, not distributed consensus
   or arbitrary network filesystems.
3. HMAC key provisioning, storage, rotation and revocation remain Host responsibilities.
4. Process freshness nonce is not strong process identity or a security sandbox.
5. The existing application worker protocol has not been globally migrated to the nonce
   handshake; compatibility default remains disabled.
6. Durable execution-outcome journaling is not yet integrated with CompositionEngine.
7. Process-tree supervision and cross-platform orphan process cleanup remain unverified.
8. Real AI, Windows GUI, Windows onedir package and forced OS-level parent termination were
   not tested in this candidate environment.
9. Legacy snapshots with neither identity field are accepted for compatibility and do not
   receive durable anti-replay protection. Partial identity metadata is rejected.

## Rollback

- Immediate baseline: untouched `Weavien-2.1.1-OFES-Resilience-Verification.zip`.
- Earlier baselines: 2.1.0 and 2.0.3 remain untouched.
- Preserve any Host-created SQLite recovery database and HMAC secret before rollback.
- Do not delete or silently migrate durable recovery state during rollback.
- Use a fresh recovery scope only after an explicit operator decision.
