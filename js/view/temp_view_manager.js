export class TempViewManager {
  constructor(registry) {
    this.registry = registry;
    this.active = null;
    this.onApply = null;
    this.onRevealSource = null;
    this.onMount = null;
    this.onUnmount = null;
    this.onEvent = null;
    this._onKeyDown = event => {
      const active = this.active;
      if (!active || event.isComposing) return;
      // A renderer may own a key while its own transient surface is active (an
      // open popover, a live cell edit, a grid selection). The hook reports
      // consumption or an apply request only; document authority stays here.
      const keyAction = active.temp?.handleKeyDown?.(event);
      if (keyAction === true) return;
      if (keyAction === "apply") {
        event.preventDefault();
        event.stopPropagation();
        if (!active.busy) {
          if (active.dirty) void this._applyActive();
          else this.dispose("committed");
        }
        return;
      }
      if (event.key === "Escape") {
        event.preventDefault();
        if (this._confirmDiscard(active)) return;
        this.dispose("cancel");
        return;
      }
      if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        void this._applyActive();
      }
    };
  }

  setHandlers({
    onApply = null,
    onRevealSource = null,
    onMount = null,
    onUnmount = null,
    onEvent = null,
  } = {}) {
    this.onApply = typeof onApply === "function" ? onApply : null;
    this.onRevealSource = typeof onRevealSource === "function" ? onRevealSource : null;
    this.onMount = typeof onMount === "function" ? onMount : null;
    this.onUnmount = typeof onUnmount === "function" ? onUnmount : null;
    this.onEvent = typeof onEvent === "function" ? onEvent : null;
  }

  get isOpen() { return Boolean(this.active); }
  get isDirty() { return Boolean(this.active?.dirty); }
  get isBusy() { return Boolean(this.active?.busy); }

  _validation(temp) {
    if (typeof temp?.validate !== "function") return { valid: true, message: "" };
    try {
      const result = temp.validate();
      if (result === true || result == null) return { valid: true, message: "" };
      if (result === false) return { valid: false, message: "内容无效" };
      if (typeof result === "string") return { valid: false, message: result };
      if (typeof result === "object") {
        return {
          valid: result.valid !== false,
          message: String(result.message ?? ""),
        };
      }
    } catch (error) {
      return { valid: false, message: String(error?.message || error || "内容无效") };
    }
    return { valid: true, message: "" };
  }

  _refreshState({ dirty = null, message = null, notice = null } = {}) {
    const active = this.active;
    if (!active) return;
    if (dirty !== null) active.dirty = Boolean(dirty);
    if (notice !== null) active.notice = String(notice || "");
    const validation = this._validation(active.temp);
    active.valid = validation.valid;
    active.root.dataset.dirty = active.dirty ? "true" : "false";
    active.root.dataset.valid = active.valid ? "true" : "false";
    active.apply.disabled = active.busy || !active.valid || !active.dirty;
    active.apply.setAttribute("aria-disabled", active.apply.disabled ? "true" : "false");
    active.status.textContent = active.busy
      ? "提交中…"
      : active.notice || validation.message || (active.dirty ? "已修改" : "未修改");
    active.status.classList.toggle("is-error", !active.valid);
    if (message !== null) active.message.textContent = String(message || "");
    this.onEvent?.("state", {
      intent: active.intent,
      dirty: active.dirty,
      valid: active.valid,
      busy: active.busy,
    });
  }

  _confirmDiscard(active) {
    // Disposal is a real discard, so Esc never throws transient work away
    // silently: the first press only warns through the generic status slot.
    if (!active.dirty || active.notice) return false;
    this._refreshState({ notice: "有未提交的修改：再按一次 Esc 放弃，或 Ctrl/Cmd+Enter 提交。" });
    return true;
  }

  _markDirty() {
    if (!this.active || this.active.busy) return;
    this._refreshState({ dirty: true, message: "", notice: "" });
  }

  async _applyActive() {
    const active = this.active;
    if (!active || active.busy) return;
    this._refreshState({ notice: "" });
    if (!active.valid) return;
    active.busy = true;
    active.message.textContent = "";
    this._refreshState();
    try {
      const proposal = active.temp.collect?.();
      if (!proposal?.type) throw new Error("temp view did not produce an apply intent");
      const result = await this.onApply?.({
        type: String(proposal.type),
        scope: "document",
        data: { ...(proposal.data ?? {}) },
      });
      if (!result?.ok) throw new Error(result?.reason || "temp apply rejected");
      if (this.active === active) this.dispose("committed");
    } catch (error) {
      if (this.active !== active) return;
      active.busy = false;
      active.message.textContent = String(error?.message || error || "提交失败");
      active.message.classList.add("is-error");
      this._refreshState();
      this.onEvent?.("error", { error, intent: active.intent });
    }
  }

  open(intent) {
    if (!intent?.renderer) return { ok: false, reason: "temp_renderer_missing" };
    if (!this.onMount) return { ok: false, reason: "temp_inline_host_unavailable" };

    const temp = this.registry.createTemp(intent.renderer, intent.data ?? {}, { intent });
    if (!temp) return { ok: false, reason: "temp_renderer_unavailable" };

    this.dispose("replace");

    const root = document.createElement("section");
    root.className = "wv-temp-inline";
    root.setAttribute("role", "group");
    root.setAttribute("aria-label", String(temp.title || "临时编辑"));

    const header = document.createElement("header");
    header.className = "wv-temp-header";
    const title = document.createElement("strong");
    title.textContent = String(temp.title || "临时编辑");
    const badge = document.createElement("span");
    badge.className = "wv-temp-badge";
    badge.textContent = "TempView";
    const status = document.createElement("span");
    status.className = "wv-temp-status";
    header.append(title, badge, status);

    const body = document.createElement("div");
    body.className = "wv-temp-body";
    body.appendChild(temp.dom);

    const footer = document.createElement("footer");
    footer.className = "wv-temp-footer";
    const left = document.createElement("div");
    left.className = "wv-temp-footer-left";
    const tools = document.createElement("div");
    tools.className = "wv-temp-tools";
    if (temp.toolbar instanceof Node) tools.appendChild(temp.toolbar);
    const message = document.createElement("span");
    message.className = "wv-temp-message";
    left.append(tools, message);
    const actions = document.createElement("div");
    actions.className = "wv-temp-actions";

    const source = document.createElement("button");
    source.type = "button";
    source.className = "wv-temp-button";
    source.textContent = "源码";

    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.className = "wv-temp-button";
    cancel.textContent = "取消";
    cancel.title = "Esc";

    const apply = document.createElement("button");
    apply.type = "button";
    apply.className = "wv-temp-button is-primary";
    apply.textContent = "提交";
    apply.title = "Ctrl/Cmd+Enter";

    actions.append(source, cancel, apply);
    footer.append(left, actions);
    root.append(header, body, footer);

    // Only stable semantic identity survives in TempView. Runtime authority is
    // rebound by EditorClient at action time (revision/range/current item).
    const current = {
      intent: {
        itemId: String(intent.itemId || ""),
        renderer: String(intent.renderer || ""),
      },
      temp,
      root,
      message,
      status,
      apply,
      mounted: false,
      dirty: false,
      valid: true,
      busy: false,
      notice: "",
      unsubscribe: null,
    };
    this.active = current;

    // Even a host that throws after attaching DOM must be rolled back through
    // the same cleanup contract as a successful mount.
    current.mounted = true;
    let mounted;
    try {
      mounted = this.onMount({ intent, dom: root });
    } catch (error) {
      this.dispose("mount-failed", { dom: root });
      this._reportCleanupError("host mount", error, current.intent);
      return { ok: false, reason: "temp_inline_mount_failed" };
    }
    if (!mounted?.ok) {
      this.dispose("mount-failed", { dom: root });
      return { ok: false, reason: mounted?.reason || "temp_inline_mount_failed" };
    }

    // Generic dirty tracking covers normal form edits and toolbar operations.
    const markDirty = () => {
      if (this.active === current) this._markDirty();
    };
    root.addEventListener("input", markDirty, true);
    root.addEventListener("change", markDirty, true);
    tools.addEventListener("click", event => {
      const control = event.target?.closest?.("button, [role='button']");
      if (control && !control.disabled) queueMicrotask(markDirty);
    }, true);
    if (typeof temp.subscribe === "function") {
      try {
        current.unsubscribe = temp.subscribe(markDirty);
      } catch (error) {
        this.dispose("subscribe-failed", { dom: root });
        this._reportCleanupError("temp.subscribe", error, current.intent);
        return { ok: false, reason: "temp_subscription_failed" };
      }
    }

    document.addEventListener("keydown", this._onKeyDown, true);

    source.addEventListener("click", async () => {
      const active = current;
      if (this.active !== active || active.busy) return;
      try {
        const result = await this.onRevealSource?.({ type: "source.reveal", scope: "view" });
        if (result?.ok === false) throw new Error(result.reason || "source reveal rejected");
        if (this.active === active) this.dispose("source");
      } catch (error) {
        if (this.active !== active) return;
        active.message.textContent = String(error?.message || error || "源码打开失败");
        active.message.classList.add("is-error");
        this.onEvent?.("error", { error, intent: active.intent });
      }
    });

    cancel.addEventListener("click", () => this.dispose("cancel", { dom: root }));
    apply.addEventListener("click", () => {
      if (this.active === current) void this._applyActive();
    });

    this._refreshState();
    queueMicrotask(() => { if (this.active === current) temp.focus?.(); });
    this.onEvent?.("open", { intent: current.intent });
    return { ok: true };
  }

  _reportCleanupError(phase, error, intent) {
    // Cleanup is best effort, but a failed host unmount would leave the temp
    // widget mounted while the shell reports the view disposed. Surface it.
    console.warn(`[Weavien temp view] ${phase} cleanup failed`, error);
    this.onEvent?.("error", {
      error,
      intent,
      phase,
    });
  }

  dispose(reason = "dispose", { dom = null } = {}) {
    const current = this.active;
    // The inline host may report an exit after another session has mounted.
    // Its DOM token identifies only that session, without carrying Source authority.
    if (!current || (dom && current.root !== dom)) return false;
    this.active = null;
    document.removeEventListener("keydown", this._onKeyDown, true);
    try { current.unsubscribe?.(); } catch (error) { this._reportCleanupError("unsubscribe", error, current.intent); }
    try { current.temp.dispose?.(); } catch (error) { this._reportCleanupError("temp.dispose", error, current.intent); }
    if (current.mounted) {
      try { this.onUnmount?.({ intent: current.intent, dom: current.root, reason }); }
      catch (error) { this._reportCleanupError("host unmount", error, current.intent); }
    }
    current.root.remove();
    this.onEvent?.("dispose", { reason, intent: current.intent, dirty: current.dirty });
    return true;
  }
}
