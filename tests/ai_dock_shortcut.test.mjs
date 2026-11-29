import assert from "node:assert/strict";
import { test } from "node:test";
import { installShellShortcuts } from "../js/shell/format_commands.js";

test("Alt+A toggles the existing AI dock and preserves its contents", t => {
  const target = new EventTarget();
  const previousWindow = globalThis.window;
  globalThis.window = target;
  t.after(() => { globalThis.window = previousWindow; });
  let composing = false;
  let toggles = 0;
  const ai = {
    visible: false, workView: "conversation", messages: ["existing answer"],
    async toggle() { toggles++; this.visible = !this.visible; },
  };
  installShellShortcuts({ editor: { isComposing: () => composing }, ai });
  const press = (props = {}) => {
    const event = Object.assign(new Event("keydown", { cancelable: true }), { key: "a", altKey: true }, props);
    target.dispatchEvent(event);
    return event.defaultPrevented;
  };
  assert.equal(press(), true);
  assert.equal(ai.visible, true);
  assert.equal(press(), true);
  assert.equal(ai.visible, false);
  assert.equal(press(), true);
  assert.equal(ai.visible, true);
  assert.equal(toggles, 3);
  assert.equal(press({ repeat: true }), true);
  assert.equal(press({ isComposing: true }), false);
  composing = true;
  assert.equal(press(), false);
  composing = false;
  assert.equal(press({ ctrlKey: true }), false);
  assert.equal(toggles, 3);
  assert.deepEqual(ai.messages, ["existing answer"]);
});

test("Alt+A uses the same AI toggle instead of the host open dispatcher", t => {
  const target = new EventTarget();
  const previousWindow = globalThis.window;
  globalThis.window = target;
  t.after(() => { globalThis.window = previousWindow; });
  let toggles = 0;
  installShellShortcuts({
    editor: { isComposing: () => false },
    ai: { async toggle() { toggles++; } },
    onAIRequest: () => assert.fail("keyboard must use the shared toggle directly"),
  });
  const event = Object.assign(new Event("keydown", { cancelable: true }), { key: "a", altKey: true });
  target.dispatchEvent(event);
  assert.equal(event.defaultPrevented, true);
  assert.equal(toggles, 1);
});
