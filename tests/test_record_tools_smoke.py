"""Node smoke test for standalone record tools; no browser required."""
import subprocess
from pathlib import Path


def test_record_tools_node():
    root = Path(__file__).resolve().parents[1]
    script = '''import fs from "node:fs";
const moduleSource=fs.readFileSync("./js/shell/record_tools.js","utf8");
const {formatRecordTimestamp, collectDocumentTasks, insertRecordTimestamp}=await import("data:text/javascript;base64,"+Buffer.from(moduleSource).toString("base64"));
import assert from "node:assert/strict";
const date = new Date(2026,10,3,9,7);
assert.equal(formatRecordTimestamp(date), "2026-11-03 09:07");
assert.equal(formatRecordTimestamp(date, "date"), "2026-11-03");
assert.equal(formatRecordTimestamp(date, "time"), "09:07");
const tasks=collectDocumentTasks("标题\\n- [ ] 一件事\\n- [x] 完成\\n普通文字\\n");
assert.equal(tasks.length,2);
assert.equal(tasks[0].line,2);
assert.equal(tasks[1].checked,true);
let applied=null, selected=null;
const editor={getSelection:()=>({from:2,to:2}),applyChanges:x=>{applied=x},setSelection:x=>{selected=x}};
assert.equal(insertRecordTimestamp(editor,"date",date),true);
assert.deepEqual(applied,{from:2,to:2,insert:"2026-11-03"});
assert.equal(selected.anchor,12);
'''
    result = subprocess.run(['node', '--input-type=module', '-e', script], cwd=root, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_record_tools_keeps_source_navigation_and_checkbox_mutation_contract():
    source = (Path(__file__).resolve().parents[1] / 'js/shell/record_tools.js').read_text(encoding='utf-8')
    assert 'editor.navigateTo({ from: task.from })' in source
    assert "origin: 'shell:record.task'" in source
    assert 'collectDocumentTasks(editor.getText())' in source
