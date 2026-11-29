from concurrent.futures import ThreadPoolExecutor, as_completed
from random import Random
from threading import Event
from time import monotonic, sleep

import pytest

from weavien.ofes import (CompositionEngine, CompositionExecutionError,
                          ElementManifest, FunctionalElement, InvocationContext,
                          LocalEndpointDirectory, OFESCoordinator, OperationContract,
                          RelationSpec)


CONFIGURATIONS = ((10, 5), (50, 20), (100, 50))
ACTIONS = ("ok", "fault", "timeout", "cancel", "recover")


def build_runtime(element_count, composition_count, seed, round_index):
    random = Random(seed + round_index); coordinator = OFESCoordinator()
    endpoints = LocalEndpointDirectory(); trace = []
    cancel_gate = Event()
    action_list = [ACTIONS[index % len(ACTIONS)] for index in range(composition_count)]
    random.shuffle(action_list)
    relations = {}; operation_maps = {}
    for index in range(composition_count):
        composition_id = f"c{index}"
        source_id, target_id = f"e{index * 2}", f"e{index * 2 + 1}"
        source = ElementManifest(source_id, "1", source_id, (
            OperationContract("read", {}, {"value": "string"}),))
        target = ElementManifest(target_id, "1", target_id, (
            OperationContract("use", {"value": "string"}, {"ok": "boolean"}),))
        coordinator.register(source); coordinator.register(target)
        action = action_list[index]
        def source_call(_payload, value=source_id, selected=action):
            if selected == "cancel": assert cancel_gate.wait(2)
            elif selected == "timeout": sleep(0.01)
            return {"value": value}
        endpoints.attach(FunctionalElement(source, {"read": source_call}))
        endpoints.attach(FunctionalElement(target, {"use": lambda _p: {"ok": True}}))
        relation = coordinator.propose_relation(RelationSpec(
            source_id, "read", target_id, "use", (("value", "value"),),
            composition_id=composition_id))
        coordinator.establish_relation(relation.id, authorized_by="stress")
        relations[composition_id] = relation
        operation_maps[composition_id] = {source_id: "read", target_id: "use"}
        trace.append((composition_id, action, source_id))
    for index in range(composition_count * 2, element_count):
        item = ElementManifest(f"e{index}", "1", f"e{index}", (
            OperationContract("idle", {}, {"value": "string"}),))
        coordinator.register(item)
        endpoints.attach(FunctionalElement(item, {"idle": lambda _p: {"value": "idle"}}))
    return coordinator, endpoints, trace, relations, operation_maps, cancel_gate


@pytest.mark.parametrize("element_count,composition_count", CONFIGURATIONS)
def test_seeded_multi_round_fault_cancel_timeout_recovery_stress(
        element_count, composition_count):
    seed = 211031
    for round_index in range(3):
        c, endpoints, trace, relations, operation_maps, cancel_gate = build_runtime(
            element_count, composition_count, seed, round_index)
        actions = {composition: action for composition, action, _source in trace}
        sources = {composition: source for composition, _action, source in trace}
        for composition, action in actions.items():
            if action in ("fault", "recover"):
                source = sources[composition]
                c.report_element_status(source, health="crashed", run_state="stopped",
                                        reason=f"seed={seed};round={round_index}")
                if action == "recover":
                    c.complete_element_recovery(c.manifest(source))
                    assert next(x for x in c.relations()
                                if x.id == relations[composition].id).state.value == "failed"

        engine = CompositionEngine(c, endpoints); outcomes = {}
        def run(composition):
            try:
                result = engine.execute(
                    operation_maps[composition], {}, composition_id=composition,
                    context=InvocationContext(invocation_id=f"r{round_index}-{composition}"),
                    timeout=0.002 if actions[composition] == "timeout" else None)
                return result.status
            except CompositionExecutionError as exc:
                return exc.execution.status
            except ValueError as exc:
                return "inactive" if "no_active_relations" in str(exc) else type(exc).__name__

        with ThreadPoolExecutor(max_workers=composition_count) as pool:
            futures = {pool.submit(run, composition): composition for composition in actions}
            cancel_ids = {f"r{round_index}-{composition}" for composition, action
                          in actions.items() if action == "cancel"}
            deadline = monotonic() + 2
            while not cancel_ids.issubset(set(engine.running_execution_ids())):
                assert monotonic() < deadline, f"cancel startup timeout trace={trace}"
                sleep(0.001)
            for composition, action in actions.items():
                if action == "cancel":
                    assert engine.cancel(f"r{round_index}-{composition}")
            cancel_gate.set()
            for future in as_completed(futures):
                outcomes[futures[future]] = future.result()

        expected = {"ok": "completed", "fault": "inactive", "timeout": "timed_out",
                    "cancel": "cancelled", "recover": "inactive"}
        assert all(outcomes[cid] == expected[action] for cid, action in actions.items()), (
            f"seed={seed} round={round_index} trace={trace} outcomes={outcomes}")
        assert engine.running_execution_ids() == (), f"seed={seed} trace={trace}"
        for relation in relations.values():
            assert c.relation_leases(relation.id) == ()
        # At least one unrelated composition always completes despite injected faults.
        assert any(status == "completed" for status in outcomes.values())
