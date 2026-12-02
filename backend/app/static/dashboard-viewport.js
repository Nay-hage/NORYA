(function initializeDashboardViewport(global) {
  const root = document.documentElement;
  let releaseFrame = null;

  function viewportTop() {
    return Number.parseFloat(global.getComputedStyle(root).scrollPaddingTop) || 0;
  }

  function isVisible(element) {
    if (!element?.isConnected) return false;
    const rect = element.getBoundingClientRect();
    return rect.bottom > viewportTop() && rect.top < global.innerHeight;
  }

  function capture() {
    const main = document.querySelector("main");
    const mainRect = main?.getBoundingClientRect();
    const viewportX = mainRect
      ? Math.min(global.innerWidth - 1, Math.max(0, mainRect.left + Math.min(32, mainRect.width / 2)))
      : Math.max(0, global.innerWidth / 2);
    const viewportY = Math.min(global.innerHeight - 1, Math.max(0, viewportTop() + 1));
    const hit = document.elementFromPoint(viewportX, viewportY);
    const element = hit?.closest("main section[id]")
      || Array.from(document.querySelectorAll("main section[id]"))
        .filter((candidate) => candidate.getBoundingClientRect().bottom > viewportY)
        .sort((left, right) => (
          left.getBoundingClientRect().top - right.getBoundingClientRect().top
        ))[0];
    return {
      element: element || null,
      top: element ? element.getBoundingClientRect().top : null,
      scrollY: global.scrollY,
    };
  }

  function restore(anchor) {
    if (!anchor) return;
    if (anchor.element?.isConnected && Number.isFinite(anchor.top)) {
      const delta = anchor.element.getBoundingClientRect().top - anchor.top;
      if (Math.abs(delta) > 0.5) global.scrollBy(0, delta);
      return;
    }
    if (Number.isFinite(anchor.scrollY)) global.scrollTo(0, anchor.scrollY);
  }

  function preserve(mutate, { keepVisible = null } = {}) {
    const anchor = capture();
    const keepVisibleWasVisible = isVisible(keepVisible);
    if (releaseFrame !== null) {
      global.cancelAnimationFrame(releaseFrame);
      releaseFrame = null;
    }
    root.classList.add("dashboard-reconciling");
    // Flush the temporary scroll behavior and anchoring rules before geometry changes.
    void root.offsetHeight;
    try {
      return mutate();
    } finally {
      restore(anchor);
      if (keepVisibleWasVisible && !isVisible(keepVisible)) {
        global.scrollBy(0, keepVisible.getBoundingClientRect().top - viewportTop());
      }
      releaseFrame = global.requestAnimationFrame(() => {
        releaseFrame = global.requestAnimationFrame(() => {
          root.classList.remove("dashboard-reconciling");
          releaseFrame = null;
        });
      });
    }
  }

  global.NoryaViewport = Object.freeze({ capture, isVisible, preserve, restore });
}(window));
