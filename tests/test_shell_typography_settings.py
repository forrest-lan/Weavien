"""Shell typography is an appearance preference, not document Source."""
from runtime.settings import SettingsStore


def test_shell_font_preferences_persist_without_changing_editor(tmp_path):
    path = tmp_path / 'settings.json'
    store = SettingsStore(path)
    original_editor = store.get('editor')
    assert store.get('appearance.uiTextContrast') == 'high'
    store.set('appearance.uiFontPreset', 'yahei')
    store.set('appearance.uiFontWeight', 'semibold')
    store.set('appearance.uiTextContrast', 'normal')
    reopened = SettingsStore(path)
    assert reopened.get('appearance.uiFontPreset') == 'yahei'
    assert reopened.get('appearance.uiFontWeight') == 'semibold'
    assert reopened.get('appearance.uiTextContrast') == 'normal'
    assert reopened.get('editor') == original_editor
    reopened.reset()
    assert reopened.get('appearance.uiFontPreset') == 'system'
    assert reopened.get('appearance.uiFontWeight') == 'medium'
    assert reopened.get('appearance.uiTextContrast') == 'high'
