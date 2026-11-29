// Official-document review UI. All checks are dispatched through PluginRuntime.
function structureHeadings(editor) {
  return (editor.getPresentation?.()?.items ?? [])
    .filter(item => item?.renderer === "heading")
    .map(item => ({
      level: Math.max(1, Math.min(6, Number(item?.data?.level) || 1)),
      from: Number(item?.data?.contentRange?.from ?? item?.source?.from ?? 0),
      to: Number(item?.data?.contentRange?.to ?? item?.source?.to ?? item?.source?.from ?? 0),
    }));
}

function levelLabel(level) {
  if (level === "error") return "错误";
  if (level === "warning") return "提醒";
  return "建议";
}

export function createOfficialChecker({ protocol, editor, setStatus, host = null, onOpen = null, onClose = null, copyReport = null, getDocumentLabel = null }) {
  let enabled = true;
  if (!host) throw new Error("review sidebar host is required");
  const overlay = document.createElement("div");
  overlay.className = "official-check-dock";
  overlay.hidden = true;
  overlay.innerHTML = `
    <section class="official-check-dialog" role="region" aria-label="稿件校核">
      <header class="official-check-head">
        <div><strong>稿件校核</strong><span class="official-check-summary">未检查</span></div>
        <button type="button" data-action="close" aria-label="关闭">×</button>
      </header>
      <div class="official-check-utilities">
        <button type="button" data-action="run">重新校核</button>
        <button type="button" data-action="copy-report">复制报告</button>
        <span>修复需作者确认；结果以当前文档版本为准</span>
      </div>
      <p class="official-check-conclusion"></p>
      <div class="official-check-list"></div>
    </section>`;
  host.appendChild(overlay);

  const list = overlay.querySelector(".official-check-list");
  const summary = overlay.querySelector(".official-check-summary");
  let result = null;
  let selectedIndex = 0;
  let applying = false;
  let checkedRevision = null;
  let checkedState = null;
  let ignoredKeys = new Set(); // Scoped to one document and one confirmed revision.
  const running = new Map();
  const documentResults = new Map();
  window.addEventListener('document.closed', event => documentResults.delete(event.detail.documentId));
  let resultDocumentId = editor.getDocumentState().documentId;

  function close() { overlay.hidden = true; onClose?.(); }

  function isCurrent() {
    const state = editor.getDocumentState();
    return checkedState && !checkedState.invalidated && checkedState.sourceStable && state.sourceStable
      && state.documentId === checkedState.documentId && state.revision === checkedState.revision;
  }

  function locate(issue) {
    const from = issue?.locateFrom ?? issue?.from;
    const to = issue?.locateTo ?? issue?.to;
    if (!isCurrent() || !editor.isValidSourceRange({ from, to })) {
      setStatus?.("审核位置已过期或无效，请重新校核");
      return false;
    }
    editor.navigateTo?.({ anchor: from, head: to });
    setStatus?.(`校核定位 · 第 ${Number(issue?.line || 1)} 行`);
  }

  /**
   * Apply one author-confirmed fix.
   *
   * Fix offsets are Source coordinates computed by Python from the text that was
   * checked. They are therefore only meaningful while the checked revision is
   * still the confirmed one, and only if they are still inside the document.
   */
  function applyFix(issue) {
    const reject = message => {
      setStatus?.(message);
      summary.textContent = message;
      return false;
    };
    const journal = editor.getJournal?.() || {};
    const revision = Number(editor.getRevision?.() ?? -1);
    // Both the confirmed revision and a stable working copy are required: while
    // edits are pending, the offsets computed from the checked text no longer
    // describe the current Source.
    if (journal.pending?.length || journal.inflight?.length
        || !isCurrent()
        || (checkedRevision !== null && revision !== Number(checkedRevision))) {
      return reject("文档已变化，请重新校核");
    }
    const from = issue?.fix?.from;
    const to = issue?.fix?.to;
    const length = Number(editor.getDocumentLength?.() ?? -1);
    if (!Number.isInteger(from) || !Number.isInteger(to) || from < 0 || to < from
        || (length >= 0 && to > length) || !editor.isValidSourceRange({ from, to })
        || editor.getTextRange(from, to) !== issue.expectedOriginal) {
      return reject("校核修复位置已失效，请重新校核");
    }
    const validation = editor.validateProposal(issue.proposal, { mode: "replace" });
    if (!validation.ok) {
      return reject(`审核修复已拒绝：${validation.reason}`);
    }
    try {
      editor.applyChanges(
        { from, to, insert: String(issue.fix.replacement ?? "") },
        { origin: "official:author-confirmed-fix" },
      );
    } catch (error) {
      return reject(`修复失败：${error?.message || error}`);
    }
    setStatus?.("修复已提交，正在同步审稿结果…");
    return true;
  }

  function issueKey(issue, index) {
    return JSON.stringify([index, issue.code || "", issue.from, issue.to, issue.message || ""]);
  }

  function reportText() {
    if (!result) return "";
    const issues = Array.isArray(result.issues) ? result.issues : [];
    const label = String(getDocumentLabel?.() || editor.getDocumentState().documentId || "未命名文档");
    const lines = [
      `稿件校核报告：${label}`,
      `文档：${checkedState?.documentId || "未知"} · revision ${checkedRevision ?? "未知"}`,
      `状态：${isCurrent() ? "当前" : "已过期（仅供参考）"}`,
      `问题：${issues.length} 项，其中已忽略 ${issues.filter((issue, index) => ignoredKeys.has(issueKey(issue, index))).length} 项`,
      result.conclusion || "",
    ];
    issues.forEach((issue, index) => {
      const label = ignoredKeys.has(issueKey(issue, index)) ? "已忽略" : "待处理";
      lines.push(`${index + 1}. [${label}][${levelLabel(issue.level)}] 第 ${Number(issue.line || 1)} 行 ${issue.message || "校核提示"}`);
      if (issue.sourceSnippet) lines.push(`   原文：${issue.sourceSnippet}`);
      if (issue.suggestion) lines.push(`   建议：${issue.suggestion}`);
    });
    return lines.join("\n");
  }

  async function copyCurrentReport() {
    if (!result) { setStatus?.("请先执行校核"); return false; }
    if (typeof copyReport !== "function") { setStatus?.("当前环境不支持复制报告"); return false; }
    try {
      const ok = await copyReport(reportText());
      setStatus?.(ok ? "校核报告已复制" : "复制失败，请检查剪贴板权限");
      return Boolean(ok);
    } catch {
      setStatus?.("复制失败，请检查剪贴板权限");
      return false;
    }
  }

  function activeIssue() {
    const issues = Array.isArray(result?.issues) ? result.issues : [];
    return issues[selectedIndex] || null;
  }

  function syncControls() {
    const issues = Array.isArray(result?.issues) ? result.issues : [];
    if (issues.length) selectedIndex = Math.max(0, Math.min(selectedIndex, issues.length - 1));
    else selectedIndex = 0;
    const issue = activeIssue();
    // Only the selected issue owns action controls. No detached toolbar or
    // actions on other issues; revision invalidation disables these in place.
    const row = list.children[selectedIndex];
    if (!issue || !row) return;
    const active = Boolean(isCurrent() && !applying);
    const ignored = ignoredKeys.has(issueKey(issue, selectedIndex));
    const accept = row.querySelector('[data-action="accept"]');
    const ignore = row.querySelector('[data-action="ignore"]');
    const next = row.querySelector('[data-action="next"]');
    if (!accept || !ignore || !next) return;
    accept.disabled = !active || ignored || !issue.fixable || !issue.fix || !issue.proposal;
    ignore.disabled = !active;
    ignore.textContent = ignored ? "取消忽略" : "忽略";
    next.disabled = !active || issues.length < 2;
  }

  function selectIssue(index, navigate = true) {
    const issues = Array.isArray(result?.issues) ? result.issues : [];
    if (!Number.isInteger(index) || index < 0 || index >= issues.length) return;
    selectedIndex = index;
    const offset = list.scrollTop;
    render(result);
    list.scrollTop = offset;
    if (navigate) locate(issues[index]);
  }

  function ignoreSelected() {
    const issue = activeIssue();
    if (!issue || !isCurrent() || applying) {
      setStatus?.("校核结果已过期，请重新校核");
      return false;
    }
    const key = issueKey(issue, selectedIndex);
    if (ignoredKeys.has(key)) ignoredKeys.delete(key);
    else ignoredKeys.add(key);
    const offset = list.scrollTop;
    render(result);
    list.scrollTop = offset;
    return true;
  }

  function nextIssue() {
    const issues = Array.isArray(result?.issues) ? result.issues : [];
    if (!isCurrent() || issues.length < 2 || applying) return;
    // Word-like 'Next': prefer unresolved issues, but keep ignored ones reachable.
    for (let delta = 1; delta <= issues.length; delta += 1) {
      const index = (selectedIndex + delta) % issues.length;
      if (!ignoredKeys.has(issueKey(issues[index], index))) {
        selectIssue(index);
        return;
      }
    }
    selectIssue((selectedIndex + 1) % issues.length);
  }

  async function acceptSelected() {
    const issue = activeIssue();
    if (!issue || applying || !isCurrent() || !issue.fixable || !issue.fix
        || ignoredKeys.has(issueKey(issue, selectedIndex))) return false;
    const documentId = checkedState.documentId;
    const oldIndex = selectedIndex;
    const before = editor.getText();
    if (!applyFix(issue)) return false;
    applying = true;
    syncControls();
    try {
      await editor.flush?.();
      const state = editor.getDocumentState();
      if (state.documentId !== documentId || !state.sourceStable) {
        setStatus?.("修复未确认或文档已切换，请检查保存状态后重新校核");
        return false;
      }
      if (editor.getText() === before) {
        setStatus?.("修复未产生正文变化，请重新校核");
        return false;
      }
      // Re-evaluate only after this explicit author action; ordinary typing
      // never triggers an automatic review or an unwanted focus change.
      const refreshed = await run();
      if (editor.getDocumentState().documentId !== documentId || !refreshed || !isCurrent()) {
        setStatus?.("修复已写入，校核结果需重新检查");
        return false;
      }
      selectedIndex = Math.min(oldIndex, Math.max(0, (refreshed.issues || []).length - 1));
      render(refreshed);
      setStatus?.("已接受修复，审稿结果已同步更新");
      return true;
    } catch (error) {
      setStatus?.(`修复已发起，但同步失败：${error?.message || error}；请重新校核`);
      return false;
    } finally {
      applying = false;
      syncControls();
    }
  }

  function render(data) {
    result = data;
    if (overlay.dataset) overlay.dataset.state = isCurrent() ? "current" : "outdated";
    list.replaceChildren();
    const counts = data?.counts || {};
    overlay.querySelector(".official-check-conclusion").textContent = data?.conclusion
      || (data?.total ? "请选择问题查看详情，再决定接受修复或忽略。" : "未发现可由确定性规则确认的问题。");
    const issues = Array.isArray(data?.issues) ? data.issues : [];
    if (selectedIndex >= issues.length) selectedIndex = Math.max(0, issues.length - 1);
    const ignoredCount = issues.filter((issue, index) => ignoredKeys.has(issueKey(issue, index))).length;
    summary.textContent = data?.total
      ? `错误 ${counts.error || 0} · 提醒 ${counts.warning || 0} · 建议 ${counts.info || 0}${ignoredCount ? ` · 已忽略 ${ignoredCount}` : ""}`
      : "未发现确定性问题";
    if (!issues.length) {
      const empty = document.createElement("div");
      empty.className = "official-check-empty";
      empty.textContent = "当前没有待处理的规则问题。";
      list.appendChild(empty);
      syncControls();
      return;
    }
    for (const [index, issue] of issues.entries()) {
      const ignored = ignoredKeys.has(issueKey(issue, index));
      const row = document.createElement("article");
      row.className = `official-check-item level-${issue.level || "info"}${ignored ? " is-ignored" : ""}${index === selectedIndex ? " is-selected" : ""}`;
      const selected = index === selectedIndex;
      row.innerHTML = `
        <button type="button" class="official-check-main" aria-pressed="${selected}">
          <span class="official-check-badge">${levelLabel(issue.level)}</span>
          <span class="official-check-copy"><strong></strong><span class="official-check-original"></span><small></small></span>
          <span class="official-check-line">第 ${Number(issue.line || 1)} 行</span>
        </button>${selected ? `
        <div class="official-check-controls" role="group" aria-label="当前问题操作">
          <button type="button" data-action="accept" title="应用这条修复并更新原文" aria-label="接受并应用修复">✓ 接受并应用</button>
          <button type="button" data-action="ignore" title="忽略或取消忽略当前问题">忽略</button>
          <button type="button" data-action="next" title="查看下一项问题" aria-label="下一项">下一项 →</button>
        </div>` : ""}`;
      row.querySelector("strong").textContent = issue.message || "校核提示";
      row.querySelector("small").textContent = issue.suggestion || "";
      row.querySelector(".official-check-original").textContent = typeof issue.sourceSnippet === "string"
        ? `原文：${issue.sourceSnippet}` : "原文范围不可用";
      row.querySelector(".official-check-main").addEventListener("click", () => selectIssue(index));
      if (selected) {
        row.querySelector('[data-action="accept"]').addEventListener("click", () => void acceptSelected());
        row.querySelector('[data-action="ignore"]').addEventListener("click", ignoreSelected);
        row.querySelector('[data-action="next"]').addEventListener("click", nextIssue);
      }
      list.appendChild(row);
    }
    syncControls();
  }

  async function check() {
    if (!enabled) return null;
    if (!protocol) {
      setStatus?.("确定性校核服务不可用");
      return null;
    }
    summary.textContent = "检查中…";
    // Flush first: the check receives the working copy, and the heading metadata
    // is derived from Presentation. Both must describe the same revision.
    const requestedDocumentId = editor.getDocumentState().documentId;
    await editor.flush?.();
    const state = editor.getDocumentState();
    if (state.documentId !== requestedDocumentId || !state.sourceStable) throw new Error("文档已变化，请重新校核");
    const previousIgnored = checkedState?.documentId === state.documentId
      && checkedRevision === state.revision ? new Set(ignoredKeys) : new Set();
    if (checkedState) checkedState.invalidated = true;
    const capture = { ...state, sourceRevision: state.revision, invalidated: false };
    const invalidateCapture = () => { capture.invalidated = true; };
    editor.addEventListener("document.ready", invalidateCapture);
    editor.addEventListener("document.change", invalidateCapture);
    const text = editor.getText();
    let response;
    try {
      const command = await protocol.runProductCommand("official.check", state.documentId, state.revision, structureHeadings(editor));
      if (!command?.ok) throw new Error(command?.reason || command?.error || "校核失败");
      response = command.result;
      if (!response?.ok) throw new Error(response?.error || "校核失败");
    } finally {
      editor.removeEventListener("document.ready", invalidateCapture);
      editor.removeEventListener("document.change", invalidateCapture);
    }
    for (const issue of response.issues || []) {
      if (Number.isSafeInteger(issue.from) && Number.isSafeInteger(issue.to)
        && issue.from >= 0 && issue.to >= issue.from && issue.to <= text.length) {
        issue.sourceSnippet = text.slice(issue.from, issue.to);
      }
      if (issue.fix && Number.isSafeInteger(issue.fix.from) && Number.isSafeInteger(issue.fix.to)
        && issue.fix.from >= 0 && issue.fix.to >= issue.fix.from && issue.fix.to <= text.length) {
        issue.expectedOriginal = text.slice(issue.fix.from, issue.fix.to);
        issue.proposal = {
          ...capture, scope: "selection", targetType: "selection", insertTargetType: "insertion",
          range: Object.freeze({ from: issue.fix.from, to: issue.fix.to }),
          insertRange: Object.freeze({ from: issue.fix.from, to: issue.fix.from }),
          sourceAtOpen: issue.expectedOriginal, resultComplete: true,
          contextComplete: true, documentTruncated: false,
        };
      }
    }
    if (capture.documentId !== editor.getDocumentState().documentId) {
      documentResults.set(capture.documentId, { result: response, checkedState: capture, checkedRevision: capture.revision, ignoredKeys: previousIgnored });
      return response;
    }
    checkedState = capture;
    checkedRevision = capture.revision;
    ignoredKeys = previousIgnored;
    render(response);
    if (!isCurrent()) summary.textContent += " · 结果已过期，请重新校核";
    setStatus?.(`稿件校核 · ${response.total || 0} 项`);
    return response;
  }

  function run() {
    const id = editor.getDocumentState().documentId;
    if (running.has(id)) return running.get(id);
    const task = check().catch(error => {
      if (editor.getDocumentState().documentId === id) summary.textContent = `校核失败：${error.message || error}`;
      throw error;
    }).finally(() => { running.delete(id); });
    running.set(id, task);
    return task;
  }

  async function open() {
    if (!enabled) return;
    await onOpen?.();
    if (!enabled) return;
    overlay.hidden = false;
    if (!result) await run();
  }

  overlay.querySelector('[data-action="close"]').addEventListener("click", close);
  overlay.querySelector('[data-action="run"]').addEventListener("click", () => void run().catch(error => setStatus?.(`校核失败：${error.message || error}`)));
  overlay.querySelector('[data-action="copy-report"]').addEventListener("click", () => void copyCurrentReport());
  const invalidate = () => {
    if (checkedState) checkedState.invalidated = true;
    if (overlay.dataset) overlay.dataset.state = 'outdated';
    if (result && !summary.textContent.includes("结果已过期")) summary.textContent += " · 结果已过期，请重新校核";
    syncControls();
  };
  editor.addEventListener("document.ready", () => {
    const id = editor.getDocumentState().documentId;
    if (id === resultDocumentId) {
      if (result && !isCurrent()) invalidate();
      return;
    }
    documentResults.set(resultDocumentId, { result, checkedState, checkedRevision, ignoredKeys: new Set(ignoredKeys), selectedIndex });
    resultDocumentId = id;
    const saved = documentResults.get(id);
    result = saved?.result || null;
    checkedState = saved?.checkedState || null;
    checkedRevision = saved?.checkedRevision ?? null;
    ignoredKeys = new Set(saved?.ignoredKeys || []);
    selectedIndex = saved?.selectedIndex ?? 0;
    if (result) {
      render(result);
      if (!isCurrent()) summary.textContent += ' · 结果已过期，请重新校核';
    } else {
      list.replaceChildren();
      summary.textContent = '未检查';
      overlay.querySelector('.official-check-conclusion').textContent = '';
      // Clearing the panel must also clear the stale outdated marker, otherwise
      // the previous document's verdict is still carried by this one.
      if (overlay.dataset) delete overlay.dataset.state;
      syncControls();
    }
  });
  editor.addEventListener("document.change", invalidate);

  return Object.freeze({ open, close, run,
    setEnabled(value) {
      const next = Boolean(value);
      if (enabled === next) return;
      enabled = next;
      if (!enabled) close();
    },
    get result() { return result; } });
}
