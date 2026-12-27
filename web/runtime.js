// Shared by the admin and paired display. Some WebViews implement AbortController
// but lack timeout()/any(). Retain cancellation on page changes in either case.
(() => {
  "use strict";
  const G = window.Guangda;
  G.deadline = (ms, parent) => {
    if (typeof AbortSignal.timeout === "function" && (!parent || typeof AbortSignal.any === "function")) {
      const timeout = AbortSignal.timeout(ms);
      return parent ? AbortSignal.any([parent, timeout]) : timeout;
    }
    const controller = new AbortController();
    const abort = () => {
      clearTimeout(timer);
      parent?.removeEventListener("abort", abort);
      controller.abort();
    };
    const timer = setTimeout(abort, ms);
    if (parent?.aborted) abort();
    else parent?.addEventListener("abort", abort, { once: true });
    return controller.signal;
  };
  // Only server JSON documents and plain lists are copied.
  G.copy = (value) => typeof structuredClone === "function"
    ? structuredClone(value)
    : JSON.parse(JSON.stringify(value));
})();
