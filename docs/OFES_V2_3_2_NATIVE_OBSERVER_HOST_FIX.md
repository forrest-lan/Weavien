# Weavien 2.3.2 — Native OFES Observer Host Fix

## Root cause

The previous observer entry used `window.open()` from the main pywebview
window. A browser-created popup is not automatically registered as a pywebview
window and does not receive `js_api`. The observer page therefore waited for
`window.pywebview.api.ofes_presentation` and eventually displayed
`Python 桌面宿主未连接`.

## Fix

- Added `OFESObserverWindow`, a dedicated native pywebview window manager.
- The observer window loads the existing local RuntimeServer workbench URL.
- It receives `NativeShellAPI` bound to the same `RuntimeBridge` as the main
  Weavien window, so existing OFES presentation/action APIs remain authoritative.
- Added `RuntimeBridge.open_ofes_observer_window` and exposed it through
  `NativeShellAPI`.
- The main UI now asks the desktop host to create/reuse the native observer.
  Browser development mode retains `window.open()` as a fallback.
- Main-window shutdown closes the observer; repeated clicks reuse the same
  native window.
- The direct-bridge generated HTML and compressed bundle were updated too.
  Direct inline transport deliberately reports the observer unavailable rather
  than opening a page without a valid HTTP runtime origin.

## Validation

- Focused Python regression: 30 passed.
- `node --check js/main.js`: passed.
- Generated direct-bridge HTML contains the OFES entry.
- Generated compressed bridge JS contains the native-host invocation.
- ZIP integrity verified after final packaging.

## Remaining manual acceptance

Run the Windows packaged app, click the OFES icon, and confirm the observer
window loads the unit/relationship list and can refresh state and execute
existing authorized actions. This environment cannot perform a real Windows
pywebview GUI acceptance.
