function importedName(parsed) {
  return String(parsed?.suggestedName || parsed?.title || '导入文档.md');
}

export function createWordImportPlugin({ protocol, runtime, setStatus, openImportedNote }) {
  let wordEnabled = false;
  let pdfEnabled = false;
  let textEnabled = false;

  async function chooseDocument(format) {
    if (!runtime.available) throw new Error('桌面版才支持文档导入');
    const picked = await runtime.call('choose_word_document', format);
    if (!picked?.ok) throw new Error(picked?.error || '无法打开文件选择窗口');
    return picked.cancelled ? null : picked.path;
  }

  async function parseDocument(path, format) {
    const command = format === 'pdf' ? 'document.import.pdf' :
      format === 'text' ? 'document.import.text' : 'document.import.word';
    const answer = await protocol.runProductCommand(command, path);
    if (!answer?.ok) throw new Error(answer?.reason || answer?.error || 'Word/WPS 导入失败');
    if (!answer.result?.ok) throw new Error(answer.result?.error || 'Word/WPS 导入失败');
    return answer.result;
  }

  async function importPathToNote(path) {
    const ext = String(path || '').toLowerCase();
    const format = ext.endsWith('.pdf') ? 'pdf' : /\.(txt|md|markdown)$/i.test(ext) ? 'text' : 'word';
    if (!path || !/\.(pdf|docx|docm|txt|md|markdown)$/i.test(path)) throw new Error('仅支持 PDF、DOCX、DOCM、TXT、Markdown');
    if (format === 'pdf' ? !pdfEnabled : format === 'text' ? !textEnabled : !wordEnabled) throw new Error('文档导入插件未启用');
    setStatus?.('正在转换文档（不会修改原文件）…');
    const parsed = await parseDocument(path, format);
    const opened = await openImportedNote(parsed, importedName(parsed));
    if (opened === false) return false;
    setStatus?.(`已转换为未保存的 Markdown 笔记 · ${parsed.title || importedName(parsed)}`);
    return true;
  }

  async function importToNote(format = 'word') {
    if (format === 'pdf' ? !pdfEnabled : format === 'text' ? !textEnabled : !wordEnabled) {
      throw new Error('文档导入插件未启用，请检查插件设置');
    }
    const path = await chooseDocument(format);
    if (!path) { setStatus?.("已取消导入"); return false; }
    setStatus?.("正在通过 Microsoft MarkItDown 转换文档…");
    const parsed = await parseDocument(path, format);
    const opened = await openImportedNote(parsed, importedName(parsed));
    if (opened === false) return false;
    const warning = parsed.warnings?.length ? `；${parsed.warnings.join(' ')}` : '';
    setStatus?.(`已导入为新笔记：${parsed.title || importedName(parsed)}${warning}`);
    return true;
  }

  return Object.freeze({
    setEnabled(value, kind = 'word') {
      if (kind === 'pdf') pdfEnabled = Boolean(value);
      else if (kind === 'text') textEnabled = Boolean(value);
      else wordEnabled = Boolean(value);
    },
    get enabled() { return wordEnabled; },
    get pdfEnabled() { return pdfEnabled; },
    get textEnabled() { return textEnabled; },
    importToNote,
    importPathToNote,
    importPdfToNote: () => importToNote('pdf'),
    importTextToNote: () => importToNote('text'),
    async importPathsToNotes(paths) {
      if (!Array.isArray(paths) || !paths.length) throw new Error('批量导入路径不能为空');
      const results = [];
      for (const path of paths) results.push(await importPathToNote(path));
      return results;
    },
  });
}
