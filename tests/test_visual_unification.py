from pathlib import Path
from hosts.window_appearance import appearance_snapshot
from hosts.daily_template_window import DAILY_TEMPLATE_HTML, DailyTemplateAPI
from hosts.template_editor_window import TemplateEditorAPI

ROOT = Path(__file__).resolve().parents[1]


def test_secondary_windows_only_expose_read_only_appearance():
    class Bridge:
        def settings_get(self, path):
            assert path == 'appearance'
            return {'theme': 'dark', 'visualStyle': 'minimal'}
    class Owner:
        bridge = Bridge()
    for api in (DailyTemplateAPI(Owner()), TemplateEditorAPI(Owner())):
        assert api.appearance_snapshot() == {'theme': 'dark', 'visualStyle': 'minimal'}
        assert not hasattr(api, 'settings_set')
    assert appearance_snapshot(object()) == {}


def test_daily_embeds_current_canonical_visuals_and_sync():
    assert (ROOT/'css/theme_visuals.css').read_text(encoding='utf-8') in DAILY_TEMPLATE_HTML
    assert (ROOT/'js/shell/standalone_appearance.js').read_text(encoding='utf-8') in DAILY_TEMPLATE_HTML
    assert 'class="wv-standalone"' in DAILY_TEMPLATE_HTML
    assert '#edf3fa' not in DAILY_TEMPLATE_HTML


def test_secondary_bundle_contains_appearance_sync_and_no_external_entry():
    import gzip
    html = (ROOT/'public/bridge/templates.html').read_text(encoding='utf-8')
    assert '<style>' in html
    assert 'Weavien visual theme layer.' in html
    assert 'wv-standalone' in html
    assert 'src="js/' not in html
    js = gzip.decompress((ROOT/'public/bridge/templates.js.gz').read_bytes()).decode()
    assert 'appearance_snapshot' in js
    assert 'visualStyle' in js


def test_legacy_palette_is_only_a_compatibility_import():
    css = (ROOT/'css/themes.css').read_text()
    assert '@import url("./theme_visuals.css")' in css
    assert '--wv-ui-bg:' not in css
