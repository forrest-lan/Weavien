"""WebView2's supported native menu extension; no DOM menus or OS hooks."""
from __future__ import annotations

import json
import logging
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)
STATE_SCRIPT = "globalThis.WeavienNativeHistory?.contextState() ?? null"


class NativeHistoryMenu:
    def __init__(self, window, url):
        self.window = window
        self.url = url
        self.control = None
        self.core = None
        self._status_core = None
        self._pending = set()
        self._selected_handlers = []
        self._initialization_subscribed = False

    def bind(self):
        self.window.events.before_show += self._before_show
        self.window.events.closed += self._closed
        return self

    def _before_show(self):
        try:
            control = self.window.native.webview  # documented pywebview platform port
            if not hasattr(control, "CoreWebView2InitializationCompleted"):
                return
            self.control = control
            control.CoreWebView2InitializationCompleted += self._initialized
            self._initialization_subscribed = True
            self.window.native.FormClosing += self._form_closing
            if control.CoreWebView2 is not None:
                self._attach_core(control.CoreWebView2)
        except Exception:
            logger.exception("Native history menu unavailable; keeping existing history entries")

    def _initialized(self, sender, args):
        if args.IsSuccess:
            core = sender.CoreWebView2
            self._bind_status_bar(core)
            self._enable_status_bar(core)
            # pywebview's own initialization handler also assigns this setting
            # from its debug flag. Reapply after all initialization handlers run.
            try:
                from System import Action
                sender.BeginInvoke(Action(lambda: self._enable_status_bar(sender.CoreWebView2)))
            except Exception:
                logger.exception("Could not schedule final WebView2 status bar enable")
            self._attach_core(core)

    def _bind_status_bar(self, core):
        # pywebview disables the native status bar during initialization when
        # debug=False. Reassert after the first navigation as well, so the
        # setting survives the host's initial page load.
        if self._status_core is core:
            return
        if self._status_core is not None:
            try:
                self._status_core.NavigationCompleted -= self._navigation_completed
            except Exception:
                logger.debug("Previous WebView2 status handler already detached", exc_info=True)
        self._status_core = core
        core.NavigationCompleted += self._navigation_completed

    def _navigation_completed(self, sender, args):
        if self._status_core is sender:
            self._enable_status_bar(sender.Settings)

    @staticmethod
    def _enable_status_bar(core):
        """Apply the native WebView2 link-status setting independently of menus."""
        try:
            settings = getattr(core, "Settings", core)
            settings.IsStatusBarEnabled = True
            enabled = bool(settings.IsStatusBarEnabled)
            if not enabled:
                raise RuntimeError("WebView2 reported IsStatusBarEnabled=False after setting it")
            logger.info("WebView2 native status bar enabled and verified")
        except Exception:
            logger.exception("WebView2 native status bar could not be enabled")

    def _attach_core(self, core):
        # Also cover a CoreWebView2 instance that finished initialization before
        # the host's before_show event subscribed to the initialization event.
        self._bind_status_bar(core)
        self._enable_status_bar(core)
        if self.core is not None:
            return
        try:
            from System import Action, String
            from System.Threading.Tasks import Task, TaskScheduler
            from System.Windows.Forms import Timer
            from Microsoft.Web.WebView2.Core import CoreWebView2ContextMenuItemKind

            if not hasattr(core, "ContextMenuRequested") or not hasattr(core.Environment, "CreateContextMenuItem"):
                return
            self._continuation = Action[Task[String]]
            self._scheduler = TaskScheduler.FromCurrentSynchronizationContext()
            self._timer_type = Timer
            self._command_kind = CoreWebView2ContextMenuItemKind.Command
            # The native WebView2 menu uses system colors and cannot follow the
            # application theme. The renderer supplies a themed editor menu.
            core.Settings.AreDefaultContextMenusEnabled = False
            core.ContextMenuRequested += self._requested
            self.core = core
            logger.info("Native menu enabled: WebView2 %s", core.Environment.BrowserVersionString)
        except Exception:
            logger.exception("Native history menu initialization failed")

    def _same_page(self):
        if self.core is None:
            return False
        expected, actual = urlsplit(self.url), urlsplit(str(self.core.Source))
        return (actual.scheme, actual.netloc, actual.path) == (expected.scheme, expected.netloc, expected.path)

    def _execute(self, script, callback):
        """Never synchronously wait for JavaScript on the WebView UI thread."""
        task = self.control.ExecuteScriptAsync(script)
        def completed(result):
            try:
                value = json.loads(str(result.Result)) if not result.IsFaulted and not result.IsCanceled else None
            except Exception:
                logger.exception("Native history script failed")
                value = None
            callback(value)
        task.ContinueWith(self._continuation(completed), self._scheduler)

    def _requested(self, sender, args):
        self._release_items()
        if not args.ContextMenuTarget.IsEditable or not self._same_page():
            return
        deferral = args.GetDeferral()
        timer = self._timer_type()
        timer.Interval = 1500
        finished = False
        def finish(value=None):
            nonlocal finished
            if finished:
                return
            finished = True
            timer.Stop()
            timer.Tick -= tick
            timer.Dispose()
            self._pending.discard(finish)
            try:
                if self.core is not None and isinstance(value, dict) and self._same_page():
                    self._remove_inspect(args.MenuItems)
                    self._augment(args.MenuItems, value)
            except Exception:
                logger.exception("Native menu extension failed; retaining default items")
            finally:
                try:
                    deferral.Complete()
                except Exception:
                    logger.debug("Menu deferral ended after control disposal", exc_info=True)
        tick = lambda sender, event: finish()
        timer.Tick += tick
        self._pending.add(finish)
        timer.Start()
        try:
            self._execute(STATE_SCRIPT, finish)
        except Exception:
            logger.exception("Native history query failed")
            finish()

    @staticmethod
    def _remove_inspect(items):
        # Release builds must not expose the embedded WebView's developer tools.
        for index in range(items.Count - 1, -1, -1):
            item = items[index]
            name = str(getattr(item, "Name", "")).lower()
            label = str(getattr(item, "Label", "")).lower()
            if name in {"inspect", "inspectelement"} or label in {"检查", "检查元素", "inspect", "inspect element"}:
                items.RemoveAt(index)

    def _augment(self, items, state):
        if not isinstance(state.get("token"), int) or not state.get("documentId"):
            return
        # Stable native names, never localized labels or numeric command IDs.
        undo_index = -1
        redo_index = -1
        for index in range(items.Count):
            item = items[index]
            name = str(item.Name).lower()
            if name == "undo":
                item.IsEnabled = bool(state.get("canUndo"))
                undo_index = index
            elif name == "redo":
                redo_index = index
        new_item = self.core.Environment.CreateContextMenuItem("重做", None, self._command_kind)
        new_item.IsEnabled = bool(state.get("canRedo"))
        token, document_id = state["token"], state["documentId"]
        def selected(sender, args):
            if self.core is None or not self._same_page():
                return
            script = f"globalThis.WeavienNativeHistory?.redo({json.dumps(token)}, {json.dumps(document_id)}) ?? false"
            try:
                self._execute(script, lambda value: None)
            except Exception:
                logger.exception("Native redo dispatch failed")
        new_item.CustomItemSelected += selected
        # Keep delegates alive until the next context request; they refer only
        # to the latest transient menu, never a document or a history stack.
        self._selected_handlers = [(new_item, selected)]
        # Native redo may be localized as "恢复" and invokes browser history.
        # Label is read-only in WebView2. Replace only that command's slot with
        # our public-Editor command; keep all other default items and positions.
        if redo_index >= 0:
            items.RemoveAt(redo_index)
            items.Insert(redo_index, new_item)
        else:
            items.Insert(undo_index + 1 if undo_index >= 0 else 0, new_item)

    def _release_items(self):
        for item, selected in self._selected_handlers:
            try:
                item.CustomItemSelected -= selected
            except Exception:
                logger.debug("Native menu item already disposed", exc_info=True)
        self._selected_handlers.clear()

    def _closed(self):
        # pywebview closed handlers run off the UI thread. BeginInvoke is the
        # public WinForms marshal; skip if the control is already disposed.
        if self.control is None:
            return
        try:
            from System import Action
            if not self.control.IsDisposed:
                self.control.BeginInvoke(Action(self._detach))
            else:
                self.core = None
                self._pending.clear()
                self._selected_handlers.clear()
        except Exception:
            logger.debug("Native menu control already closed", exc_info=True)

    def _form_closing(self, sender, args):
        # Public WinForms event is on the UI thread, before disposal. pywebview's
        # own closing handler runs first; do not detach on a cancelled close.
        if not args.Cancel:
            self._detach()

    def _detach(self):
        if self._status_core is not None:
            try:
                self._status_core.NavigationCompleted -= self._navigation_completed
            except Exception:
                logger.debug("WebView2 status handler already detached", exc_info=True)
            self._status_core = None
        if self.core is not None:
            self.core.ContextMenuRequested -= self._requested
        self.core = None
        for finish in tuple(self._pending):
            finish()
        self._release_items()
        if self.control is not None and self._initialization_subscribed:
            self.control.CoreWebView2InitializationCompleted -= self._initialized
            self._initialization_subscribed = False
            self.window.native.FormClosing -= self._form_closing
