from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_daily_workbench_stays_in_main_content_without_ofes_surface():
    html = (ROOT / 'index.html').read_text(encoding='utf-8')
    app_main = html.index('id="app-main"')
    sidebar = html.index('id="sidebar"')
    daily = html.index('id="daily-workbench"')
    editor = html.index('id="editor"')
    assert app_main < sidebar < daily < editor
    assert 'id="ofes-workspace"' not in html
    css = (ROOT / 'css/daily_workbench.css').read_text(encoding='utf-8')
    assert '.daily-workbench{position:relative' in css
    assert 'flex:1 1 0' in css


def test_knowledge_controls_keep_primary_actions_visible_and_maintenance_collapsible():
    js = (ROOT / 'js/plugins/knowledge_library_panel.js').read_text(encoding='utf-8')
    css = (ROOT / 'css/theme_visuals.css').read_text(encoding='utf-8')
    assert "chooseFolderButton.textContent = '选择资料文件夹'" in js
    assert "importFileButton.textContent = '导入单个文件'" in js
    assert "maintenance.className = 'plugin-knowledge-maintenance'" in js
    assert 'maintenance.append(maintenanceTitle, utilityRow)' in js
    assert 'sourceActions.append(chooseFolderButton, importFileButton)' in js
    assert 'folderRow.append(folderInput)' in js
    assert 'searchRow.append(queryInput, searchButton)' in js
    assert '.plugin-knowledge-source-actions' in css
