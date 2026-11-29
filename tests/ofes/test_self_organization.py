import pytest
from weavien.ofes.contracts import ElementManifest, OperationContract
from weavien.ofes.coordinator import OFESCoordinator, RelationState
from weavien.ofes.self_organization import CapabilityNeed, ProposalState, SelfOrganizationBroker


def setup():
    c = OFESCoordinator()
    c.register(ElementManifest(id='provider.local', version='1.0', name='Local KB', operations=(
        OperationContract(id='knowledge.find', inputs={'query':'string'}, outputs={'sources':'array'}),)))
    c.register(ElementManifest(id='provider.remote', version='1.0', name='Remote KB', operations=(
        OperationContract(id='knowledge.search', inputs={'query':'string'}, outputs={'sources':'array'}),)))
    c.register(ElementManifest(id='consumer.ai', version='1.0', name='AI', operations=(
        OperationContract(id='ai.summarize', inputs={'sources':'array','style':'string'}, outputs={'summary':'string'}),)))
    return c


def test_units_can_propose_matching_relationships_but_not_activate_them():
    c = setup(); broker = SelfOrganizationBroker(c)
    proposals = broker.propose_need(CapabilityNeed('consumer.ai','ai.summarize',{'sources':'array'},'research'), proposer_id='consumer.ai')
    assert len(proposals) == 2
    assert all(p.state == ProposalState.PENDING for p in proposals)
    assert c.relations() == ()
    with pytest.raises(PermissionError, match='requires_authorization'):
        broker.review(proposals[0].id, approved=True)
    with pytest.raises(PermissionError, match="provider_consent_required"):
        broker.review(proposals[0].id, approved=True, authorized=True)
    broker.provider_review(proposals[0].id, provider_id=proposals[0].spec.source_element, accepted=True)
    relation = broker.review(proposals[0].id, approved=True, authorized=True)
    assert relation.state == RelationState.ACTIVE
    assert broker.proposals(state=ProposalState.ACCEPTED)[0].id == proposals[0].id


def test_proposals_can_be_rejected_or_withdrawn_without_creating_relations():
    c = setup(); broker = SelfOrganizationBroker(c)
    proposals = broker.propose_need(CapabilityNeed('consumer.ai','ai.summarize',{'sources':'array'},'research'), proposer_id='consumer.ai')
    assert broker.review(proposals[0].id, approved=False) is None
    assert broker.proposals(state=ProposalState.REJECTED)
    withdrawn = broker.withdraw(proposals[1].id)
    assert withdrawn.state == ProposalState.WITHDRAWN
    assert c.relations() == ()


def test_need_rejects_unknown_consumer_input_and_stale_contract_on_acceptance():
    c = setup(); broker = SelfOrganizationBroker(c)
    with pytest.raises(ValueError, match='inputs_invalid'):
        broker.propose_need(CapabilityNeed('consumer.ai','ai.summarize',{'unknown':'array'},'research'), proposer_id='consumer.ai')
    proposals = broker.propose_need(CapabilityNeed('consumer.ai','ai.summarize',{'sources':'array'},'research'), proposer_id='consumer.ai')
    stale = next(p for p in proposals if p.spec.source_element=='provider.local')
    broker.provider_review(stale.id, provider_id='provider.local', accepted=True)
    c.unregister('provider.local')
    with pytest.raises(KeyError, match='element_not_found'):
        broker.review(stale.id, approved=True, authorized=True)


def test_provider_consent_is_bound_to_provider_identity_and_does_not_activate():
    c = setup(); broker = SelfOrganizationBroker(c)
    proposals = broker.propose_need(
        CapabilityNeed('consumer.ai', 'ai.summarize', {'sources': 'array'}, 'research'),
        proposer_id='consumer.ai')
    proposal = proposals[0]
    with pytest.raises(PermissionError, match='provider_identity_mismatch'):
        broker.provider_review(proposal.id, provider_id='provider.remote', accepted=True)
    accepted = broker.provider_review(
        proposal.id, provider_id=proposal.spec.source_element, accepted=True)
    assert accepted.state == ProposalState.PENDING
    assert accepted.provider_accepted is True
    assert c.relations() == ()  # provider consent is not user authorization


def test_consumer_identity_is_required_to_propose_a_capability_need():
    c = setup(); broker = SelfOrganizationBroker(c)
    need = CapabilityNeed('consumer.ai', 'ai.summarize', {'sources': 'array'}, 'research')
    with pytest.raises(PermissionError, match='must_be_proposed_by_consumer'):
        broker.propose_need(need, proposer_id='provider.local')
