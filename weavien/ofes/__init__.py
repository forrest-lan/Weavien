"""OFES: experimental open functional element system for Weavien."""
from .contracts import (ElementHealth, ElementLifecycle, ElementManifest,
                        ElementRunState, InvocationContext, OperationContract,
                        ResourceRequirement)
from .element import FunctionalElement
from .knowledge_unit import KnowledgeUnit
from .composition_engine import (CompositionEngine, CompositionExecution, CompositionRunState,
                                 CompositionExecutionError, DataTransfer, ElementExecution)
from .nested import NestedCompositionElement
from .registry import ElementRegistry, Relation, CapabilityRecord, CapabilityRegistry, CapabilityRouter
from .composition import Composition, CompositionStep
from .coordinator import (ElementStatusRecord, OFESCoordinator, LocalEndpointDirectory,
                          RelationRecord, RelationSpec, RelationState)
from .intent import CompositionPlan, IntentCompositionService, IntentRequest, PlannedStep
from .resource_leases import (CallbackState, LeaseState, ResourceLease,
                              ResourceLeaseManager)
from .lease_store import LeaseJournal
from .capability_gateway import CapabilityGateway

__all__ = [
    "Composition", "CompositionStep", "CompositionEngine", "CompositionExecution",
    "CompositionRunState", "ElementExecution", "ElementManifest", "ElementRegistry",
    "FunctionalElement", "KnowledgeUnit", "ElementLifecycle", "ElementHealth", "ElementRunState",
    "InvocationContext", "OperationContract", "Relation",
    "NestedCompositionElement", "CompositionExecutionError",
    "DataTransfer", "ResourceRequirement",
    "AutonomousWorkbenchService", "build_real_workbench",
    "CapabilityRecord", "CapabilityRegistry", "CapabilityRouter",
    "OFESCoordinator", "LocalEndpointDirectory", "ElementStatusRecord",
    "RelationRecord", "RelationSpec", "RelationState",
    "CompositionPlan", "IntentCompositionService", "IntentRequest", "PlannedStep",
    "LeaseState", "CallbackState", "ResourceLease", "ResourceLeaseManager",
    "LeaseJournal",
    "CapabilityGateway",
    "RecoveryJournal", "RecoveryManager", "RecoveryPlan", "RecoveryFinding",
    "DurableCheckpointStore", "HMACSnapshotAuthenticator",
    "PlatformElement",
]
from .platform_element import PlatformElement

from .recovery import (RecoveryJournal, RecoveryManager, RecoveryPlan, RecoveryFinding,
                       DurableCheckpointStore, HMACSnapshotAuthenticator)


def __getattr__(name):
    """Keep workbench exports compatible without loading business units eagerly.

    Importing ``weavien.ofes.knowledge_unit`` still initializes the package,
    but the standalone path must not load AI Analysis or Knowledge Summary.
    """
    if name in {"AutonomousWorkbenchService", "build_real_workbench"}:
        from .real_capabilities import AutonomousWorkbenchService, build_real_workbench
        globals().update({
            "AutonomousWorkbenchService": AutonomousWorkbenchService,
            "build_real_workbench": build_real_workbench,
        })
        return globals()[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
