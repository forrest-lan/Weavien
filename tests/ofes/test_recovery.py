import json
import pytest
from weavien.ofes import (OFESCoordinator, ElementManifest, OperationContract,
    RelationSpec, RecoveryManager, RecoveryJournal)


def setup():
    c = OFESCoordinator()
    c.register(ElementManifest('a','1','A',(OperationContract('read',{}, {'x':'string'}),)))
    c.register(ElementManifest('b','1','B',(OperationContract('write',{'x':'string'}, {'ok':'boolean'}),)))
    r = c.propose_relation(RelationSpec('a','read','b','write',(('x','x'),),composition_id='test'))
    c.establish_relation(r.id,authorized_by='user')
    return c,r


def test_snapshot_no_grants_callbacks_or_payloads():
    c,r = setup()
    snap = c.recovery_snapshot()
    assert len(snap['relations']) == 1
    assert all(x not in json.dumps(snap) for x in ('granted_permissions','invocation_payload','release_callback'))


def test_journal_corruption_detection(tmp_path):
    c,_ = setup(); path=tmp_path/'state'/'recovery.json'; j=RecoveryJournal()
    assert len(j.save(path,c.recovery_snapshot())) == 64
    envelope=json.loads(path.read_text()); envelope['snapshot']['relations'][0]['purpose']='tampered'
    path.write_text(json.dumps(envelope))
    with pytest.raises(ValueError,match='checksum'):
        j.load(path)


def test_new_proposals_not_active_and_idempotent():
    old,rel=setup(); snapshot=old.recovery_snapshot()
    current,_=setup(); manager=RecoveryManager()
    result=manager.restore_proposals(current,snapshot,available_element_ids=['a','b'])
    assert rel.id in result
    new_id=result[rel.id]
    assert new_id != rel.id
    assert next(x for x in current.relations() if x.id==new_id).state.value=='proposed'
    assert manager.restore_proposals(current,snapshot,available_element_ids=['a','b']) == result
    assert manager.reauthorize(current,new_id,authorized_by='fresh',permissions=()).state.value=='authorized'
    assert current.activate_relation(new_id,authorized=True).state.value=='active'


def test_unreleased_resources_block_reconstruction():
    old,rel=setup()
    old.acquire_lease(rel.id,resource_key='cache:k',owner='a',ttl_seconds=30)
    snapshot=old.recovery_snapshot()
    current,_=setup(); manager=RecoveryManager()
    assert manager.create_plan(snapshot,available_element_ids=['a','b']).blocked
    assert manager.restore_proposals(current,snapshot,available_element_ids=['a','b']) == {}


def test_missing_member_blocks_only_relevant_relation():
    c,r=setup(); snapshot=c.recovery_snapshot(); manager=RecoveryManager()
    findings=manager.create_plan(snapshot,available_element_ids=['a']).findings
    assert any(x.kind=='relation_missing_member' and x.subject_id==r.id for x in findings)


def test_missing_permission_rejected_after_recovery():
    c=OFESCoordinator()
    c.register(ElementManifest('s','1','S',(OperationContract('read',{}, {'x':'string'},permissions=('read',)),)))
    c.register(ElementManifest('t','1','T',(OperationContract('write',{'x':'string'}, {'ok':'boolean'},permissions=('write',)),)))
    rel=c.propose_relation(RelationSpec('s','read','t','write',(('x','x'),)))
    with pytest.raises(PermissionError,match='relation_permission_required'):
        c.reauthorize_relation(rel.id,authorized_by='user',permissions=('read',))
    assert c.reauthorize_relation(rel.id,authorized_by='user',permissions=('read','write')).state.value=='authorized'
