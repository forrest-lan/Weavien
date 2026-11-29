# OFES Core Evolution Protocol

Status: architecture contract for Weavien 2.0 integration

## 1. Ontology: no privileged business element

Every runtime participant is a `FunctionalElement`: platform/presentation,
editor, AI, knowledge, document, daily-work, storage, and nested compositions
all declare identity, operations, capabilities, permissions, resources, and
lifecycle through the same manifest contract. No business element owns another
or has an intrinsic higher rank. The bootstrap/host may start the process and
provide trusted transport, but is deliberately outside business composition
and has no authority to rewrite element state or relationships.

`PlatformElement` is an ordinary adapter exposing presentation and
user-interaction dispatch. It may render a Python-authored Presentation and
forward user actions to existing host APIs. It must not discover capabilities,
choose topology, authorize relations, or execute business operations.

## 2. Autonomy contract

An element retains stable identity, implementation ownership, private state,
resource ownership, policy, and lifecycle independent of any composition.
Composition receives invocation rights only through declared operation
contracts and granted permissions; it receives no ownership transfer.
CM6 remains the sole editor-state authority; DocumentAPI and FileSystemService
retain their existing document/file semantics.

## 3. Coupling contract

Coupling is an explicit relation between operation endpoints. Discovery is
advisory. Establishment requires contract compatibility, policy checks, and
explicit authorization. A coupling context is scoped to one composition/run;
it must not be written into the element's persistent configuration. Relation
identity is stable for the same endpoint pair, operation pair, mapping, and
purpose. Re-discovery must not create duplicate active/proposed relations.

## 4. Closure contract

A composition is itself an element with a declared external interface. Its
internal members and relations remain behind that interface. External elements
may invoke only exposed operations. Nested composition preserves member
identity and does not copy or absorb member ownership. The composition's
execution policy cannot broaden member permissions.

## 5. Execution contract

Each invocation receives an isolated context containing composition/run IDs,
input data, granted permissions, cancellation/deadline metadata, and trace
identity. Persistent element state is not implicitly shared between concurrent
runs. Stateful or exclusive resources require explicit locking/lease semantics;
read-only/stateless capabilities may be shared subject to provider guarantees.

## 6. Decoupling contract

Decoupling stops new work on the relation, then drains or cancels in-flight
work according to its declared policy, resolves pending transfers, releases
leases/subscriptions/locks, and removes only composition-scoped context. It
must not stop, unregister, reset, or delete either endpoint. Dissolved relation
history remains auditable but is excluded from the current topology.

## 7. Autonomy recovery contract

After successful decoupling the element returns to its pre-coupling lifecycle
availability, unless an independent failure or user action changed it. Recovery
is not a reset: persistent state and resources remain intact; temporary context
is discarded; produced artifacts remain owned by their declared owner and are
not silently merged into element state. Failure recovery must be idempotent.

## 8. No privileged element principle

Platform is not a container-owner. Editor is not a privileged special case.
AI, knowledge, document, and nested composition are peers. The host bootstrap
is a minimal trusted substrate, not a business orchestrator. Security authority
comes from explicit policy and permission checks, not element hierarchy.

## 9. Acceptance invariants

- Registering or unregistering a presentation element does not mutate business
  element identity or lifecycle.
- Any conforming element can be coupled if contracts and policies permit.
- A composition can be exposed as another element without member duplication.
- Decoupling one relation does not dissolve unrelated relations.
- Re-discovery is idempotent and dissolved history is not current topology.
- After repeated couple/decouple cycles, endpoint identity, persistent state,
  resources, and independent invocation remain intact.
- Multiple compositions never share mutable invocation context implicitly.
- Renderer cannot create relations or choose execution topology.
