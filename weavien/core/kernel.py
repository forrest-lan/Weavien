"""Knowledge core composition; concrete hosts and editors stay outside."""
from .product_kernel import ProductKernel
from .plugin_runtime import PluginRuntime


class WeavienKernel:
    API_VERSION = 1

    def __init__(self, workspace, *, content_registry=None, registrars=None, plugin_settings_path=None):
        self.documents = ProductKernel(workspace)
        self.plugins = PluginRuntime(self.documents, content_registry=content_registry,
                                     registrars=registrars, settings_path=plugin_settings_path)
