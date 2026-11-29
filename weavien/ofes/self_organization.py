"""Opt-in self-organization: units may propose relations, never activate them."""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from threading import RLock
from uuid import uuid4
from typing import Mapping
from .coordinator import OFESCoordinator, RelationSpec, RelationRecord

class ProposalState(str, Enum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"

@dataclass(frozen=True, slots=True)
class CapabilityNeed:
    consumer_id: str
    operation_id: str
    inputs: Mapping[str, str]
    purpose: str

@dataclass(frozen=True, slots=True)
class RelationProposal:
    id: str
    proposer_id: str
    need: CapabilityNeed
    spec: RelationSpec
    state: ProposalState
    compatibility: float
    rationale: str
    provider_accepted: bool = False

class SelfOrganizationBroker:
    """Collect unit-originated proposals; approval is separate from proposal."""
    def __init__(self, coordinator: OFESCoordinator):
        self.coordinator = coordinator
        self._proposals: dict[str, RelationProposal] = {}
        self._lock = RLock()

    def propose_need(self, need: CapabilityNeed, *, proposer_id: str) -> tuple[RelationProposal, ...]:
        if not proposer_id:
            raise ValueError("proposal_identity_required")
        if proposer_id != need.consumer_id:
            raise PermissionError("capability_need_must_be_proposed_by_consumer")
        target = self.coordinator._manifest(need.consumer_id).operation(need.operation_id)
        if not need.inputs or not set(need.inputs).issubset(target.inputs):
            raise ValueError("capability_need_inputs_invalid")
        candidates = []
        for item in self.coordinator.discover():
            source_id, source_op = item["element_id"], item["operation"]
            if source_id == need.consumer_id:
                continue
            mapping = []
            for target_field, expected in need.inputs.items():
                matches = [name for name, actual in source_op.outputs.items()
                           if actual == expected or "any" in (actual, expected)]
                if matches:
                    mapping.append((target_field, matches[0]))
            if len(mapping) != len(need.inputs):
                continue
            spec = RelationSpec(source_id, source_op.id, need.consumer_id,
                                need.operation_id, tuple(mapping), purpose=need.purpose)
            proposal = RelationProposal(
                f"proposal-{uuid4().hex}", proposer_id, need, spec,
                ProposalState.PENDING, len(mapping) / len(need.inputs),
                f"{source_id}.{source_op.id} satisfies {len(mapping)}/{len(need.inputs)} requested fields",
            )
            candidates.append(proposal)
        with self._lock:
            for proposal in candidates:
                self._proposals[proposal.id] = proposal
        return tuple(sorted(candidates, key=lambda p: (-p.compatibility, p.spec.source_element)))

    def review(self, proposal_id: str, *, approved: bool, authorized: bool = False,
               permissions: tuple[str, ...] = ()) -> RelationRecord | None:
        if approved and authorized is not True:
            raise PermissionError("self_organization_activation_requires_authorization")
        with self._lock:
            proposal = self._proposals[proposal_id]
            if proposal.state != ProposalState.PENDING:
                raise ValueError("proposal_not_pending")
            if not approved:
                self._proposals[proposal_id] = RelationProposal(
                    proposal.id, proposal.proposer_id, proposal.need, proposal.spec,
                    ProposalState.REJECTED, proposal.compatibility, proposal.rationale,
                    proposal.provider_accepted)
                return None
            if not proposal.provider_accepted:
                raise PermissionError("provider_consent_required")
            # Re-run contract validation at acceptance time; manifests may have changed.
            relation = self.coordinator.propose_relation(proposal.spec, created_by=proposal.proposer_id)
            relation = self.coordinator.establish_relation(
                relation.id, authorized_by=proposal.proposer_id,
                permissions=permissions)
            self._proposals[proposal_id] = RelationProposal(
                proposal.id, proposal.proposer_id, proposal.need, proposal.spec,
                ProposalState.ACCEPTED, proposal.compatibility, proposal.rationale,
                proposal.provider_accepted)
            return relation

    def provider_review(self, proposal_id: str, *, provider_id: str, accepted: bool) -> RelationProposal:
        """Record provider-side consent; this never activates a relation."""
        with self._lock:
            proposal = self._proposals[proposal_id]
            if proposal.state != ProposalState.PENDING:
                raise ValueError("proposal_not_pending")
            if provider_id != proposal.spec.source_element:
                raise PermissionError("proposal_provider_identity_mismatch")
            updated = RelationProposal(
                proposal.id, proposal.proposer_id, proposal.need, proposal.spec,
                ProposalState.PENDING, proposal.compatibility, proposal.rationale,
                bool(accepted),
            )
            self._proposals[proposal_id] = updated
            return updated

    def withdraw(self, proposal_id: str) -> RelationProposal:
        with self._lock:
            proposal = self._proposals[proposal_id]
            if proposal.state != ProposalState.PENDING:
                raise ValueError("proposal_not_pending")
            updated = RelationProposal(proposal.id, proposal.proposer_id, proposal.need,
                proposal.spec, ProposalState.WITHDRAWN, proposal.compatibility, proposal.rationale,
                proposal.provider_accepted)
            self._proposals[proposal_id] = updated
            return updated

    def proposals(self, *, state: ProposalState | None = None) -> tuple[RelationProposal, ...]:
        with self._lock:
            items = tuple(self._proposals.values())
        if state is not None:
            items = tuple(p for p in items if p.state == state)
        return tuple(sorted(items, key=lambda p: p.id))
