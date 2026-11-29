"""Image insertion product plugin declaration, implemented by host + JS plugin.

The runtime contribution controls availability, not document transactions.
Image bytes belong to HostRuntime; the standard Markdown reference is inserted
by the existing Editor Adapter after its normal document checks.
"""
from weavien.contracts import PluginContributions, PluginManifest, PluginType
from weavien.core.plugin_runtime import Plugin


def build_image_assets_plugin() -> Plugin:
    def activate(context):
        context.register_integration("image.assets", {"surface": "format", "apiVersion": 1})

    return Plugin(PluginManifest(
        id="weavien.image-assets", version="1.0.0", name="图片资源",
        type=PluginType.SERVICE,
        contributes=PluginContributions(integrations=("image.assets",)),
        permissions=("integration.register",),
    ), activate)
