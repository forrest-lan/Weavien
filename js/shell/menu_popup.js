/** Menu popup presentation only. Actions are supplied by the Workbench;
 * this module never imports the editor, document protocol, or PluginRuntime.
 * Keep native editor context menus out of this component.
 */
// The popup is Shell-owned UI state, not a plugin registry or editor state.
let activeMenuPopup = null;
export function getActiveMenuPopup() { return activeMenuPopup; }
export function closeMenuPopup() {
  if (!activeMenuPopup) return;
  activeMenuPopup.button?.setAttribute("aria-expanded", "false");
  activeMenuPopup.element?.remove();
  activeMenuPopup = null;
}

export function showMenuPopup(anchor, items, { point = null } = {}) {
  closeMenuPopup();
  const popup = document.createElement("div");
  popup.className = "app-menu-popup";
  popup.setAttribute("role", "menu");
  // Measure off-screen without exposing a first-paint jump before the popup is
  // positioned.  The stylesheet also removes the entrance animation so opening
  // a menu is immediate rather than visually trailing the click.
  popup.style.visibility = "hidden";
  // One child-menu owner per popup: removing a sibling's DOM must also clear
  // its state. Otherwise returning to "Export" can leave a stale reference.
  let activeChildPopup = null;
  let activeChildEntry = null;
  const hideActiveChild = () => {
    activeChildPopup?.remove();
    activeChildEntry?.setAttribute("aria-expanded", "false");
    activeChildPopup = null;
    activeChildEntry = null;
  };
  for (const item of items) {
    if (item.separator) {
      const separator = document.createElement("div");
      separator.className = "menu-separator";
      separator.setAttribute("role", "separator");
      popup.appendChild(separator);
      continue;
    }
    const entry = document.createElement("button");
    entry.type = "button";
    entry.setAttribute("role", "menuitem");
    entry.disabled = Boolean(item.disabled);
    const label = document.createElement("span");
    label.textContent = item.label;
    entry.appendChild(label);
    if (item.shortcut) {
      const shortcut = document.createElement("span");
      shortcut.className = "menu-shortcut";
      shortcut.textContent = item.shortcut;
      entry.appendChild(shortcut);
    }
    if (item.title) entry.title = item.title;
    if (Array.isArray(item.children)) {
      entry.classList.add("menu-submenu-trigger");
      entry.setAttribute("aria-haspopup", "menu");
      entry.setAttribute("aria-expanded", "false");
      const arrow = document.createElement("span");
      arrow.className = "menu-submenu-arrow";
      arrow.textContent = "›";
      arrow.setAttribute("aria-hidden", "true");
      entry.appendChild(arrow);
      const hideChild = () => {
        if (activeChildEntry === entry) hideActiveChild();
      };
      const showChild = () => {
        if (entry.disabled || activeChildEntry === entry) return;
        hideActiveChild();
        const childPopup = document.createElement("div");
        childPopup.className = "menu-submenu-popup";
        childPopup.setAttribute("role", "menu");
        for (const child of item.children) {
          if (child.separator) {
            const separator = document.createElement("div");
            separator.className = "menu-separator";
            separator.setAttribute("role", "separator");
            childPopup.appendChild(separator);
            continue;
          }
          const childEntry = document.createElement("button");
          childEntry.type = "button";
          childEntry.setAttribute("role", "menuitem");
          childEntry.textContent = child.label;
          childEntry.title = child.title || "";
          childEntry.disabled = Boolean(child.disabled);
          childEntry.addEventListener("click", () => {
            if (childEntry.disabled) return;
            closeMenuPopup();
            child.action?.();
          });
          childPopup.appendChild(childEntry);
        }
        popup.appendChild(childPopup);
        activeChildPopup = childPopup;
        activeChildEntry = entry;
        const parentRect = entry.getBoundingClientRect();
        const rootRect = popup.getBoundingClientRect();
        const childWidth = childPopup.offsetWidth;
        const childHeight = childPopup.offsetHeight;
        const opensLeft = rootRect.right + childWidth > window.innerWidth - 8;
        childPopup.style.left = opensLeft ? `${-childWidth + 3}px` : `${rootRect.width - 3}px`;
        childPopup.style.top = `${Math.max(0, Math.min(parentRect.top - rootRect.top - 5, window.innerHeight - rootRect.top - childHeight - 8))}px`;
        entry.setAttribute("aria-expanded", "true");
      };
      entry.addEventListener("mouseenter", showChild);
      entry.addEventListener("focus", showChild);
      entry.addEventListener("click", event => { event.stopPropagation(); if (activeChildEntry === entry) hideChild(); else showChild(); });
      entry.addEventListener("keydown", event => {
        if (event.key === "ArrowRight") { event.preventDefault(); showChild(); activeChildPopup?.querySelector("button:not(:disabled)")?.focus(); }
        if (event.key === "ArrowLeft") { event.preventDefault(); hideChild(); entry.focus(); }
      });
    } else {
      entry.addEventListener("mouseenter", hideActiveChild);
      entry.addEventListener("click", () => { if (!entry.disabled) { closeMenuPopup(); item.action?.(); } });
    }
    popup.appendChild(entry);
  }
  // Moving away from the popup closes its child immediately, but leaves the
  // top-level menu open so hovering another menu-heading can switch it.
  popup.addEventListener("mouseleave", hideActiveChild);
  document.body.appendChild(popup);
  const rect = point
    ? { left: point.x, top: point.y, right: point.x, bottom: point.y }
    : anchor.getBoundingClientRect();
  const width = popup.offsetWidth;
  const height = popup.offsetHeight;
  let left = rect.left;
  let top = point ? rect.top : rect.bottom + 3;
  if (left + width > window.innerWidth - 8) left = window.innerWidth - width - 8;
  if (top + height > window.innerHeight - 8) top = Math.max(8, rect.top - (point ? height : height + 3));
  popup.style.left = `${Math.max(8, left)}px`;
  popup.style.top = `${Math.max(8, top)}px`;
  popup.style.visibility = "";
  anchor?.setAttribute?.("aria-expanded", "true");
  activeMenuPopup = { button: point ? null : anchor, element: popup };
}

