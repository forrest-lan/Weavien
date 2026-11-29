import { iconMarkup } from "../shell/ui_icons.js";
function getKnowledgeHostApi() {
  const api = window.pywebview?.api;
  if (!api) {
    throw new Error('此操作需要 Weavien 桌面版；浏览器模式不支持系统文件夹选择和保存对话框。');
  }
  return api;
}

function formatKnowledgeResult(command, result) {
  if (!result || typeof result !== 'object') return String(result ?? '');
  if (command === 'knowledge.index_folder') {
    return `文件夹索引完成\n扫描文件：${result.scanned ?? 0}\n新增或更新：${result.indexed ?? 0}\n未变化：${result.unchanged ?? 0}\n跳过空文件：${(result.skipped || []).length}\n错误：${(result.errors || []).length}` +
      ((result.skipped || []).length ? `\n\n已跳过（空文件或无可索引文本）：\n${result.skipped.slice(0, 8).map(item => item.path).join('\n')}` : '') +
      ((result.errors || []).length ? `\n\n索引失败：\n${result.errors.slice(0, 12).map(item => `${item.path}: ${item.error}`).join('\n')}` : '');
  }
  if (command === 'knowledge.list_sources') {
    const rows = result.sources || [];
    return rows.length ? `已收录来源（${rows.length}）\n\n` + rows.map((item, i) =>
      `${i + 1}. ${item.title}（${item.chunks} 个片段）\n   ${item.path}`
    ).join('\n\n') : '知识库还没有来源。请先索引一个包含 Markdown 或 TXT 的文件夹。';
  }
  if (command === 'knowledge.search') {
    const rows = result.results || [];
    return rows.length ? rows.map((item, i) =>
      `${i + 1}. ${item.title || item.path || '未命名文章'}${item.heading ? `\n   ${item.heading}` : ''}\n   ${item.path || ''}\n   ${(item.content || '').slice(0, 500)}`
    ).join('\n\n') : '没有找到相关内容。可尝试更短的关键词，或先索引作者文章文件夹。';
  }
  if (command === 'notes.reindex') {
    const queued = Number(result.queued || 0);
    const removed = Number(result.removed || 0);
    return `笔记索引已更新\n已加入队列：${queued}\n已移除失效条目：${removed}` +
      (result.directory ? `\n工作空间：${result.directory}` : '\n尚未设置工作空间。');
  }
  if (command === 'knowledge.remove_source') {
    return result.fileDeleted === false
      ? `已从索引移除：${result.path || result.sourceId}\n原始文件未删除。`
      : `已从索引移除：${result.path || result.sourceId}`;
  }
  if (command === 'knowledge.organize_fragments') {
    const groups = result.groups || [];
    return groups.length ? `主题归组建议（${result.method || '本地规则'}）\n\n` + groups.map((group, i) =>
      `${i + 1}. ${group.suggestedTopic}（${group.count} 个片段）\n` +
      (group.fragments || []).map(fragment => `   • ${fragment.title}${fragment.heading ? ` / ${fragment.heading}` : ''}\n     ${fragment.path}\n     ${fragment.preview || ''}`).join('\n')
    ).join('\n\n') + `\n\n${result.note || '仅为建议，不会修改原始文章。'}` : '暂未发现足够相似的文章片段。';
  }
  return JSON.stringify(result, null, 2);
}

function renderKnowledgeCard(item, { actions = [] } = {}) {
  const card = document.createElement('article');
  card.className = 'plugin-knowledge-card';
  const head = document.createElement('div');
  head.className = 'plugin-knowledge-card-head';
  if (item.badge) {
    const badge = document.createElement('span');
    badge.className = 'plugin-knowledge-badge';
    badge.textContent = item.badge;
    head.appendChild(badge);
  }
  const title = document.createElement('strong');
  title.textContent = item.title || '未命名资料';
  head.appendChild(title);
  card.appendChild(head);
  if (item.meta) {
    const meta = document.createElement('div');
    meta.className = 'plugin-knowledge-card-meta';
    meta.textContent = item.meta;
    card.appendChild(meta);
  }
  if (item.path) {
    const path = document.createElement('div');
    path.className = 'plugin-knowledge-card-path';
    path.textContent = item.path;
    card.appendChild(path);
  }
  if (item.body) {
    const body = document.createElement('div');
    body.className = 'plugin-knowledge-card-body';
    body.textContent = item.body;
    card.appendChild(body);
  }
  if (actions.length) {
    const actionRow = document.createElement('div');
    actionRow.className = 'plugin-knowledge-card-actions';
    for (const action of actions) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'panel-action';
      button.textContent = action.label;
      button.title = action.title || '';
      button.disabled = Boolean(action.disabled);
      button.addEventListener('click', event => {
        event.stopPropagation();
        if (!button.disabled) void action.onClick?.();
      });
      actionRow.appendChild(button);
    }
    card.appendChild(actionRow);
  }
  return card;
}

function renderKnowledgeSources(container, sources = [], { onRemove = null } = {}) {
  container.replaceChildren();
  if (!sources.length) {
    const empty = document.createElement('div');
    empty.className = 'plugin-knowledge-empty';
    empty.textContent = '还没有知识源。请选择资料文件夹并更新索引。';
    container.appendChild(empty);
    return;
  }
  for (const source of sources) {
    container.appendChild(renderKnowledgeCard({
      badge: source.badge || '知识源',
      title: source.title || source.path,
      meta: source.meta || `${source.chunks || 0} 个片段`,
      path: source.path || '',
    }, {
      actions: source.sourceId && typeof onRemove === 'function' && source.removable !== false ? [{
        label: '移除索引',
        title: '仅从知识库索引移除，不会删除原始文件',
        onClick: () => onRemove(source),
      }] : [],
    }));
  }
}

function renderKnowledgeResults(container, results = [], { onOpenSource = null } = {}) {
  container.replaceChildren();
  if (!results.length) {
    container.replaceChildren();
    return;
  }
  for (const item of results) {
    container.appendChild(renderKnowledgeCard({
      badge: '知识源',
      title: item.title || item.path,
      meta: item.heading || '',
      path: item.path || '',
      body: String(item.snippet || item.content || '').slice(0, 220),
    }, {
      actions: item.path && typeof onOpenSource === 'function' ? [{
        label: '打开来源',
        title: '打开原始文档并定位到检索片段',
        onClick: () => onOpenSource(item),
      }] : [],
    }));
  }
}

/** Knowledge-library feature UI plus its use of the generic sidebar slot. */
export function createPluginPanels({ protocol, outline, getActiveDocument, setStatus, disablePlugin, openKnowledgeSource }) {
  const sidebar = document.querySelector('#sidebar');
  const tabs = sidebar?.querySelector('.sidebar-tabs');
  const content = sidebar?.querySelector('.sidebar-content');
  const mounted = new Map();
  const closed = new Set(); // Explicitly dismissed tabs must stay gone across contribution refreshes.
  let latestPanels = [];
  let latestCommands = [];
  let selection = null;

  async function refresh(item) {
    const state = mounted.get(item.id);
    if (!state || !state.section.classList.contains('active')) return;
    const active = getActiveDocument();
    const isKnowledge = state.descriptor.kind === 'knowledge';
    const isGlobal = state.descriptor.context === 'global';
    if (!isGlobal && !active?.documentId) {
      state.output.textContent = '没有活动文档';
      return;
    }
    const documentId = isGlobal ? null : (active?.documentId || null);
    const revision = active?.revision;
    const token = ++state.token;
    state.output.textContent = '正在读取…';
    try {
      // Only commands declared in the active contribution snapshot are used.
      const answer = await protocol.runProductCommand(state.descriptor.command, documentId);
      if (mounted.get(item.id) !== state || token !== state.token) return;
      const current = getActiveDocument();
      if (!isGlobal && (current?.documentId !== documentId || current?.revision !== revision)) return;
      if (!answer?.ok) throw new Error(answer?.error || '插件命令失败');
      const result = answer.result;
      if (isKnowledge) {
        const sourceCount = Number(result?.sourceCount || 0);
        const chunks = Number(result?.chunks || 0);
        state.output.textContent = `${result?.message || '知识源为只读参考资料'}\n知识源：${sourceCount} 个 / ${chunks} 个片段`;
        void state.loadKnowledgeSources?.().catch(error => setStatus?.(`读取知识源失败：${error.message || error}`));
      } else if (result && typeof result === 'object') {
        const labels = { characters: '字符', lines: '行数', paragraphs: '段落', title: '标题' };
        state.output.textContent = Object.entries(result)
          .filter(([key]) => key in labels)
          .map(([key, value]) => `${labels[key]}：${String(value)}`).join('\n') || JSON.stringify(result);
      } else state.output.textContent = String(result ?? '');
    } catch (error) {
      if (mounted.get(item.id) !== state || token !== state.token) return;
      state.output.textContent = `操作失败：${error.message || error}`;
      setStatus?.(state.output.textContent);
    }
  }

  // Both mounting and the Help menu must see the same eligible contributions.
  function eligiblePanels(panels, commands) {
    const commandIds = new Set(commands.map(item => item.id));
    return panels.filter(item => item && item.descriptor?.surface === 'sidebar'
      && ['activeDocument', 'global'].includes(item.descriptor?.context)
      && typeof item.descriptor.command === 'string'
      && commandIds.has(item.descriptor.command));
  }

  function sync(panels = [], commands = []) {
    latestPanels = panels;
    latestCommands = commands;
    const valid = eligiblePanels(panels, commands);
    const next = new Set(valid.map(item => item.id));
    // A removed/deactivated contribution cannot retain an obsolete closed-tab preference.
    for (const id of closed) if (!next.has(id)) closed.delete(id);
    for (const [id, state] of mounted) {
      if (next.has(id)) continue;
      state.token++;
      const wasActive = state.section.classList.contains('active');
      state.tabHost.remove(); state.section.remove(); mounted.delete(id);
      if (selection === id) selection = null;
      if (wasActive) outline.activateTab('outline');
    }
    for (const item of valid) {
      if (closed.has(item.id)) continue;
      const key = JSON.stringify(item.descriptor);
      const existing = mounted.get(item.id);
      if (existing) {
        if (existing.key !== key) {
          existing.key = key;
          existing.descriptor = item.descriptor;
          existing.tab.textContent = item.descriptor.title || item.id;
          existing.headingLabel.textContent = existing.tab.textContent;
          existing.token++;
          void refresh(item);
        }
        continue;
      }
      if (!tabs || !content) continue;
      const tabName = `plugin-${item.id}`;
      // Two sibling controls, not a button nested within a button. Closing
      // removes this tab from Shell without deactivating its plugin.
      const tabHost = document.createElement('div');
      tabHost.className = 'plugin-tab-host';
      const tab = document.createElement('button');
      tab.type = 'button'; tab.className = 'tab-btn'; tab.dataset.tab = tabName;
      tab.textContent = item.descriptor.title || item.id;
      const close = document.createElement('button'); close.type = 'button';
      close.className = 'plugin-tab-close'; close.innerHTML = iconMarkup('close');
      close.title = '关闭插件面板（插件仍运行）'; close.setAttribute('aria-label', `关闭${tab.textContent}面板`);
      tabHost.append(tab, close);
      const section = document.createElement('section');
      section.id = `panel-${tabName}`; section.className = 'sidebar-panel';
      const heading = document.createElement('div');
      heading.className = 'panel-title plugin-panel-heading';
      const headingLabel = document.createElement('span'); headingLabel.textContent = tab.textContent;
      heading.append(headingLabel);
      const output = document.createElement('pre'); output.className = 'plugin-panel-output';
      let knowledgeLoader = null;
      output.textContent = item.descriptor.kind === 'knowledge' ? '正在读取本地知识库…' : '点击刷新查看当前文档';
      const action = document.createElement('button'); action.type = 'button';
      action.className = 'panel-action plugin-panel-refresh'; action.textContent = '刷新';
      section.append(heading);
      if (item.descriptor.kind === 'knowledge') {
        const folderLabel = document.createElement('label');
        folderLabel.className = 'plugin-knowledge-label'; folderLabel.textContent = '知识源文件夹';
        const folderInput = document.createElement('input');
        folderInput.type = 'text'; folderInput.className = 'plugin-knowledge-input';
        folderInput.placeholder = '例如 D:\\\\Writing\\\\References';
        folderInput.setAttribute('aria-label', '知识源文件夹路径');
        const importFileButton = document.createElement('button');
        importFileButton.type = 'button'; importFileButton.className = 'panel-action';
        importFileButton.textContent = '导入文件';
        const chooseFolderButton = document.createElement('button');
        chooseFolderButton.type = 'button'; chooseFolderButton.className = 'panel-action'; chooseFolderButton.textContent = '选择文件夹';
        const indexButton = document.createElement('button');
        indexButton.type = 'button'; indexButton.className = 'panel-action'; indexButton.textContent = '索引文件夹';
        const queryLabel = document.createElement('label');
        queryLabel.className = 'plugin-knowledge-label'; queryLabel.textContent = '检索知识';
        const queryInput = document.createElement('input');
        queryInput.type = 'text'; queryInput.className = 'plugin-knowledge-input';
        queryInput.placeholder = '输入主题、关键词或问题';
        queryInput.setAttribute('aria-label', '知识检索词');
        const searchButton = document.createElement('button');
        searchButton.type = 'button'; searchButton.className = 'panel-action'; searchButton.textContent = '搜索';
        const sourcesButton = document.createElement('button');
        sourcesButton.type = 'button'; sourcesButton.className = 'panel-action'; sourcesButton.textContent = '刷新列表';
        const organizeButton = document.createElement('button');
        organizeButton.type = 'button'; organizeButton.className = 'panel-action'; organizeButton.textContent = '整理主题';
        organizeButton.title = '基于已索引片段给出主题归组建议，不会修改原文';
        const reindexNotesButton = document.createElement('button');
        reindexNotesButton.type = 'button'; reindexNotesButton.className = 'panel-action'; reindexNotesButton.textContent = '重建笔记索引';
        reindexNotesButton.title = '重新索引当前工作空间的笔记，供每日工作台和 AI 检索';
        // Keep the frequent two-step flow visible. The folder picker already
        // starts indexing; manual reindexing belongs with maintenance actions.
        chooseFolderButton.textContent = '选择资料文件夹';
        importFileButton.textContent = '导入单个文件';
        indexButton.textContent = '更新资料索引';
        const sourceActions = document.createElement('div');
        sourceActions.className = 'plugin-knowledge-source-actions';
        sourceActions.append(chooseFolderButton, importFileButton);
        const folderRow = document.createElement('div');
        folderRow.className = 'plugin-knowledge-path-row';
        folderInput.placeholder = '尚未选择资料文件夹';
        folderRow.append(folderInput);
        const folderHint = document.createElement('p');
        folderHint.className = 'plugin-knowledge-hint';
        folderHint.textContent = '选择文件夹后自动建立索引；资料只读，不影响工作空间。';
        const searchRow = document.createElement('div');
        searchRow.className = 'plugin-knowledge-row plugin-knowledge-search-row';
        searchRow.append(queryInput, searchButton);
        const maintenance = document.createElement('details');
        maintenance.className = 'plugin-knowledge-maintenance';
        const maintenanceTitle = document.createElement('summary');
        maintenanceTitle.textContent = '管理与维护';
        const utilityRow = document.createElement('div');
        utilityRow.className = 'plugin-knowledge-actions';
        utilityRow.append(indexButton, sourcesButton, organizeButton, reindexNotesButton, action);
        maintenance.append(maintenanceTitle, utilityRow);
        const listHost = document.createElement('div');
        listHost.className = 'plugin-knowledge-list';
        output.classList.add('plugin-knowledge-status');
        section.append(folderLabel, sourceActions, folderRow, folderHint, queryLabel, searchRow, output, listHost, maintenance);
        const setKnowledgeBusy = value => {
          importFileButton.disabled = chooseFolderButton.disabled = indexButton.disabled = searchButton.disabled = sourcesButton.disabled = organizeButton.disabled = reindexNotesButton.disabled = value;
        };
        const runKnowledge = async (command, ...args) => {
          output.textContent = '处理中…';
          setKnowledgeBusy(true);
          try {
            const answer = await protocol.runProductCommand(command, ...args);
            if (!answer?.ok) throw new Error(answer?.error || '知识库操作失败');
            if (command === 'knowledge.search') {
              const rows = answer.result?.results || [];
              output.textContent = rows.length ? "找到 " + rows.length + " 条相关知识源片段。" : "没有找到相关可靠知识片段。";
              renderKnowledgeResults(listHost, rows, { onOpenSource: openKnowledgeSource });
            } else if (command === 'knowledge.sources.list') {
              const rows = (answer.result?.sources || []).map(source => ({
                sourceId: source.source_id,
                title: source.name || source.source_uri,
                path: source.source_uri,
                badge: source.source_type === 'workspace' ? '工作空间' :
                  source.source_type === 'external_folder' ? '外部文件夹' : '外部文件',
                meta: `${source.active ? '当前启用' : '未激活'} · ${source.index_status || '待索引'}`,
                removable: source.source_type !== 'workspace',
                registryId: source.source_id,
              }));
              output.textContent = rows.length ? `已登记 ${rows.length} 个知识来源。` : '还没有知识来源。';
              renderKnowledgeSources(listHost, rows, { onRemove: removeSource });
            } else {
              output.textContent = formatKnowledgeResult(command, answer.result);
            }
            return answer;
          } catch (error) {
            output.textContent = `操作失败：${error.message || error}`;
            setStatus?.(output.textContent);
            return null;
          } finally {
            setKnowledgeBusy(false);
          }
        };
        const runKnowledgeIndex = async folder => {
          output.textContent = '正在启动后台索引…';
          setKnowledgeBusy(true);
          try {
            const started = await protocol.runProductCommand('knowledge.index_folder_start', folder);
            if (!started?.ok) throw new Error(started?.error || '无法启动知识库索引');
            const jobId = started.result?.jobId;
            if (!jobId) throw new Error('知识库索引未返回任务 ID');
            let job = null;
            while (true) {
              const response = await protocol.runProductCommand('knowledge.index_status', jobId);
              if (!response?.ok) throw new Error(response?.error || '无法读取索引进度');
              job = response.result || {};
              if (job.state === 'queued' || job.state === 'running') {
                const total = Number(job.total || 0);
                const done = Number(job.done || 0);
                output.textContent = `后台索引中：${done}/${total || '?'}\n${job.current || ''}`;
                await new Promise(resolve => setTimeout(resolve, 600));
                continue;
              }
              break;
            }
            if (job.state === 'cancelled') {
              output.textContent = '知识库索引已取消。';
            } else if (job.state === 'failed') {
              throw new Error(job.error || '知识库索引失败');
            } else if (job.state === 'completed_with_errors') {
              output.textContent = `索引部分完成，存在失败文件：\n${formatKnowledgeResult('knowledge.index_folder', job.result || {})}`;
              setStatus?.('知识库索引部分完成，请检查失败文件');
              await loadKnowledgeSources();
            } else {
              output.textContent = formatKnowledgeResult('knowledge.index_folder', job.result || {});
              await loadKnowledgeSources();
            }
          } catch (error) {
            output.textContent = `索引失败：${error.message || error}`;
            setStatus?.(output.textContent);
          } finally {
            setKnowledgeBusy(false);
          }
        };
        importFileButton.addEventListener('click', async () => {
          try {
            const picked = await getKnowledgeHostApi().choose_knowledge_file();
            if (!picked?.ok) throw new Error(picked?.error || '无法选择知识源文件');
            if (picked.cancelled) return;
            await runKnowledge('knowledge.import_file', picked.path);
            const message = output.textContent;
            await loadKnowledgeSources();
            output.textContent = message.startsWith('{') ? `已导入知识源：${picked.path}` : message;
          } catch (error) {
            output.textContent = `导入失败：${error.message || error}`;
            setStatus?.(output.textContent);
          }
        });
        indexButton.addEventListener('click', () => {
          const folder = folderInput.value.trim();
          if (!folder) { output.textContent = '请先输入本地文件夹路径。'; return; }
          void runKnowledgeIndex(folder);
        });
        chooseFolderButton.addEventListener('click', async () => {
          try {
            const picked = await getKnowledgeHostApi().choose_knowledge_directory();
            if (!picked?.ok) throw new Error(picked?.error || '无法打开文件夹选择窗口');
            if (picked.cancelled) return;
            folderInput.value = picked.directory || '';
            output.textContent = `已选择知识来源文件夹：\n${folderInput.value}\n\n正在后台建立或更新知识索引；不会切换当前工作区，也不会修改原始文件。`;
            void runKnowledgeIndex(folderInput.value);
          } catch (error) {
            output.textContent = `选择文件夹失败：${error.message || error}`;
          }
        });
        searchButton.addEventListener('click', () => {
          const query = queryInput.value.trim();
          if (!query) { output.textContent = '请输入检索关键词或问题。'; return; }
          void runKnowledge('knowledge.search', query, 8);
        });
        queryInput.addEventListener('keydown', event => {
          if (event.key === 'Enter') searchButton.click();
        });
        const loadKnowledgeSources = async () => {
          const answer = await protocol.runProductCommand('knowledge.sources.list');
          if (!answer?.ok) throw new Error(answer?.error || '无法读取知识来源列表');
          const rows = (answer.result?.sources || []).map(source => ({
            sourceId: source.source_id,
            title: source.name || source.source_uri,
            path: source.source_uri,
            badge: source.source_type === 'workspace' ? '工作空间' :
              source.source_type === 'external_folder' ? '外部文件夹' : '外部文件',
            meta: `${source.active ? '当前启用' : '未激活'} · ${source.index_status || '待索引'}`,
            removable: source.source_type !== 'workspace',
            registryId: source.source_id,
          }));
          renderKnowledgeSources(listHost, rows, { onRemove: removeSource });
        };
        const removeSource = async source => {
          const sourceName = source.title || source.path;
          const promptText = '仅从知识库索引移除 "' + sourceName + '"？' + String.fromCharCode(10) + '原始文件不会被删除。';
          if (!globalThis.confirm || !globalThis.confirm(promptText)) return;
          const command = source.registryId ? 'knowledge.sources.remove' : 'knowledge.remove_source';
          const answer = await runKnowledge(command, source.registryId || source.sourceId);
          if (answer && answer.ok) {
            output.textContent = formatKnowledgeResult('knowledge.remove_source', answer.result || {});
            await loadKnowledgeSources();
          }
        };
        sourcesButton.addEventListener('click', () => void loadKnowledgeSources().catch(error => {
          output.textContent = `读取知识源失败：${error.message || error}`;
        }));
        organizeButton.addEventListener('click', () => void runKnowledge('knowledge.organize_fragments'));
        reindexNotesButton.addEventListener('click', () => void runKnowledge('notes.reindex'));
        knowledgeLoader = loadKnowledgeSources;
      } else {
        section.append(output, action);
      }
      tabs.appendChild(tabHost); content.appendChild(section);
      const state = { tabHost, tab, section, headingLabel, output, descriptor: item.descriptor, key, token: 0 };
      if (knowledgeLoader) state.loadKnowledgeSources = knowledgeLoader;
      mounted.set(item.id, state);
      tab.addEventListener('click', () => {
        selection = item.id;
        outline.activateTab(tabName);
        outline.open();
        void refresh(item);
      });
      action.addEventListener('click', () => void refresh(item));
      close.addEventListener('click', () => {
        const state = mounted.get(item.id);
        if (!state) return;
        state.token++; // Invalidate an in-flight refresh before removing the panel.
        const wasActive = state.section.classList.contains('active');
        state.tabHost.remove();
        state.section.remove();
        mounted.delete(item.id);
        closed.add(item.id);
        if (selection === item.id) selection = null;
        if (wasActive) outline.activateTab('outline');
      });
    }
  }

  function available() {
    return eligiblePanels(latestPanels, latestCommands)
      .map(item => ({ id: item.id, title: item.descriptor.title || item.id,
        closed: closed.has(item.id), actions: Array.isArray(item.descriptor.actions) ? item.descriptor.actions : [] }));
  }

  function open(id) {
    if (!available().some(item => item.id === id)) return false;
    closed.delete(id);
    sync(latestPanels, latestCommands);
    if (!mounted.has(id)) return false;
    selection = id;
    outline.activateTab(`plugin-${id}`);
    outline.open();
    void refresh({ id });
    return true;
  }

  function documentChanged() {
    const state = selection ? mounted.get(selection) : null;
    if (state && state.descriptor.context !== 'global') {
      void refresh({ id: selection });
    }
  }

  function dispose() {
    sync([], []);
    closed.clear();
  }
  return Object.freeze({ sync, open, available, documentChanged, dispose });
}
