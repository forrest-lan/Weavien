from weavien.ofes import FunctionalElement, OFESCoordinator, PlatformElement


def test_platform_is_an_ordinary_functional_element_peer():
    calls = []
    platform = PlatformElement(
        "platform.main", "Main Platform",
        lambda state: {"layout": "workspace", "revision": state["revision"]},
        lambda action: calls.append(action) or {"accepted": True},
    )
    assert isinstance(platform, FunctionalElement)
    assert set(platform.manifest.declared_capabilities) == {
        "presentation.render", "interaction.dispatch"
    }
    assert platform.invoke("workspace.present", {"state": {"revision": 3}}) == {
        "presentation": {"layout": "workspace", "revision": 3}
    }
    assert platform.invoke("workspace.dispatch", {"action": {"type": "open"}}) == {
        "result": {"accepted": True}
    }
    assert calls == [{"type": "open"}]


def test_platform_registration_does_not_grant_privileged_coordinator_role():
    platform = PlatformElement("platform", "Platform", lambda _: {}, lambda _: {})
    coordinator = OFESCoordinator()
    coordinator.register(platform.manifest)
    assert coordinator.discover()
    # Coordinator sees a manifest only; it does not acquire the endpoint or
    # special authority over other elements.
    assert coordinator.manifest("platform").id == "platform"
