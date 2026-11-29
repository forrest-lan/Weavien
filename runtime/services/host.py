from __future__ import annotations


class HostServicesMixin:
    def settings_snapshot(self):
        return self.host.settings.snapshot()

    def settings_get(self, path: str = ""):
        return self.host.settings.get(path)

    def settings_set(self, path: str, value):
        return self._safe(self.host.settings.set, path, value)

    def settings_update(self, values):
        return self._safe(self.host.settings.update, values)

    def settings_reset(self):
        return self._safe(self.host.settings.reset)

    # Exports are owned by active product-plugin contributions; the host sink
    # only exposes whichever formats are currently registered.
    def export_docx(self, text: str, filename: str = "untitled.docx", style: str = "official",
                    open_with: str = "default", theme: str = "light", source_path: str | None = None):
        return self._safe(self.host.exports.export, "docx", text, filename, style, open_with, theme, source_path)

    def render_official_preview(self, text: str):
        return self._safe(self.host.office.render_official_preview, text)

    def render_print_html(self, text: str, title: str = "Document", theme: str = "light", source_path=None):
        return self._safe(self.host.office.render_print_html, text, title, theme, source_path)

    def export_html(self, text: str, filename: str = "untitled.html", theme: str = "light", source_path: str | None = None):
        return self._safe(self.host.exports.export, "html", text, filename, theme, source_path)

    def export_pdf(self, text: str, filename: str = "untitled.pdf", theme: str = "light", source_path: str | None = None):
        return self._safe(self.host.exports.export, "pdf", text, filename, theme, source_path)

    def export_list(self):
        return self.host.exports.list()
