(function (root) {
  "use strict";

  const MAX_TIMER_DELAY = 0x7fffffff;

  function emptyState(status, error = null) {
    return { status, data: null, fetchedAt: null, sourceTime: null, historical: false, error };
  }

  function parseEndpoint(endpoint) {
    if (typeof endpoint !== "string" || /[\\\s]/.test(endpoint)) return null;
    const parts = /^(https?):\/\/([^/?#]+)([^?#]*)(\?[^#]*)?$/i.exec(endpoint);
    if (!parts) return null;
    const [, scheme, authority, path, search = ""] = parts;
    if (/[{}@]/.test(authority) || /[{}]/.test(search)) return null;
    try {
      const { origin, protocol } = new URL(scheme + "://" + authority);
      const anonymousHttp = protocol === "http:";
      if (anonymousHttp && (search || /[{}]/.test(path) ||
          new URL(endpoint).pathname !== (path || "/"))) return null;
      return { origin, path, search, anonymousHttp };
    } catch {
      return null;
    }
  }

  function requestURL(template, path, query) {
    const pathname = template.path.replace(/\{([^/{}]+)\}/g, (_, name) => {
      if (!Object.prototype.hasOwnProperty.call(path, name) || path[name] === undefined) {
        throw new TypeError("Missing path parameter");
      }
      return encodeURIComponent(String(path[name]));
    });
    // URL parsing would normalize dot segments and leave the granted route.
    if (/[{}]/.test(pathname) || /(?:^|\/)(?:\.|%2e){1,2}(?:\/|$)/i.test(pathname)) {
      throw new TypeError("Invalid path segment");
    }
    const url = new URL(template.origin + pathname + template.search);
    for (const [name, value] of Object.entries(query)) {
      if (url.searchParams.has(name)) throw new TypeError("Fixed query parameter");
      url.searchParams.append(name, String(value));
    }
    return url.href;
  }

  function emptyParameters(value) {
    return Object.prototype.toString.call(value) === "[object Object]" && Object.keys(value).length === 0;
  }

  function isAnonymousPage(parameters, path, query, headers, body) {
    // Only the approved pagination JSON may cross this plaintext connection.
    return Object.keys(parameters).every(key => ["path", "query", "header", "body"].includes(key)) &&
      emptyParameters(path) && emptyParameters(query) &&
      headers.keys().next().done && body != null && typeof body === "object" &&
      Object.keys(body).every(key => key === "pageNo" || key === "pageSize") &&
      Object.prototype.hasOwnProperty.call(body, "pageNo") && body.pageNo === 1 &&
      Object.prototype.hasOwnProperty.call(body, "pageSize") && body.pageSize === 1;
  }

  function create(options) {
    const { method, endpoint, readOnly } = options.operation || {};
    const template = parseEndpoint(endpoint);
    const fetchRequest = options.fetch || root.fetch.bind(root);
    const now = options.now || Date.now;
    // The v1 clock and timer pair share a timeline. Browser deadlines use elapsed time.
    const hasV1Clock = options.now && options.setTimeout && options.clearTimeout;
    const elapsedNow = options.monotonicNow || (hasV1Clock ? now : () => root.performance.now());
    const schedule = options.setTimeout || root.setTimeout.bind(root);
    const unschedule = options.clearTimeout || root.clearTimeout.bind(root);
    const timeoutMs = options.timeoutMs === undefined ? 30000 : options.timeoutMs;
    if (!Number.isInteger(timeoutMs) || timeoutMs <= 0) {
      throw new RangeError("Expected a positive integer timeoutMs");
    }

    function isGranted() {
      const grants = options.grants;
      const readable = (method === "GET" && readOnly === undefined) ||
        ((method === "GET" || method === "POST") && readOnly === true);
      return template && readable && (!template.anonymousHttp || method === "POST") &&
        Array.isArray(grants) && grants.some(grant => grant && grant.method === method &&
          grant.endpoint === endpoint && (!template.anonymousHttp ||
            (Object.prototype.hasOwnProperty.call(grant, "allowAnonymousHttp") && grant.allowAnonymousHttp === true)));
    }

    let state = emptyState("idle");
    let current = null;

    function settle(request, abort) {
      if (request.timer !== null) unschedule(request.timer);
      if (abort) request.controller.abort();
      request.resolve();
    }

    function finish(request, nextState, abort = false) {
      if (current !== request) return;
      current = null;
      state = nextState;
      settle(request, abort);
    }

    function cancel() {
      if (current) finish(current, emptyState("cancelled", { code: "cancelled" }), true);
    }

    function checkGrant() {
      if (isGranted()) return true;
      const blocked = emptyState("blocked", { code: "not_granted" });
      if (current) finish(current, blocked, true);
      else state = blocked;
      return false;
    }

    function getState() {
      if (current || state.status === "success") checkGrant();
      return { ...state };
    }

    function remainingTime(request) {
      return timeoutMs - (elapsedNow() - request.started);
    }

    function withinDeadline(request, remaining) {
      if (current !== request) return false;
      if (remaining > 0) return true;
      finish(request, emptyState("error", { code: "timeout" }), true);
      return false;
    }

    function scheduleTimeout(request) {
      const remaining = remainingTime(request);
      if (!withinDeadline(request, remaining)) return;
      const delay = Math.min(MAX_TIMER_DELAY, Math.ceil(remaining));
      request.timer = schedule(() => {
        if (current === request) scheduleTimeout(request);
      }, delay);
    }

    function acceptsResponse(request) {
      return withinDeadline(request, remainingTime(request)) && checkGrant();
    }

    function finishResponse(request, nextState) {
      if (acceptsResponse(request)) finish(request, nextState);
    }

    async function receive(request, url, init) {
      try {
        const response = await fetchRequest(url, init);
        if (!acceptsResponse(request)) return;
        if (!response.ok) {
          const code = response.status === 401 ? "unauthorized" :
            response.status === 403 ? "forbidden" : "http";
          finishResponse(request, emptyState("error", { code, status: response.status }));
          return;
        }
        const envelope = await response.json();
        if (!acceptsResponse(request)) return;
        if (envelope === null || typeof envelope !== "object" ||
            !Object.prototype.hasOwnProperty.call(envelope, "data") ||
            (envelope.sourceTime != null && typeof envelope.sourceTime !== "string")) {
          finishResponse(request, emptyState("error", { code: "invalid_response" }));
          return;
        }
        finishResponse(request, {
          status: "success",
          data: envelope.data,
          fetchedAt: now(),
          sourceTime: envelope.sourceTime ?? null,
          historical: false,
          error: null
        });
      } catch {
        finishResponse(request, emptyState("error", { code: "request_failed" }));
      }
    }

    function query(parameters = {}) {
      return new Promise(resolve => {
        const previous = current;
        const request = { controller: new AbortController(), resolve, timer: null };
        // Claim this call before notifying the old transport: abort listeners can query again.
        current = request;
        state = emptyState("loading");
        if (previous) settle(previous, true);
        if (current !== request || !checkGrant()) return;

        try {
          const { path = {}, query = {}, header = {}, body } = parameters;
          const anonymous = template.anonymousHttp;
          const headers = new Headers(header);
          if (anonymous && !isAnonymousPage(parameters, path, query, headers, body)) {
            finish(request, emptyState("blocked", { code: "invalid_parameters" }));
            return;
          }
          const url = anonymous ? endpoint : requestURL(template, path, query);
          const init = {
            method, headers, credentials: anonymous ? "omit" : "include", redirect: "error",
            cache: "no-store", signal: request.controller.signal
          };
          if (anonymous) init.referrerPolicy = "no-referrer";
          if (method === "POST") {
            headers.set("Content-Type", "application/json");
            init.body = anonymous ? '{"pageNo":1,"pageSize":1}' : JSON.stringify(body);
          }
          if (current !== request || !checkGrant()) return;
          request.started = elapsedNow();
          scheduleTimeout(request);
          if (current === request) receive(request, url, init);
        } catch {
          finish(request, emptyState(template.anonymousHttp ? "blocked" : "error", { code: "invalid_parameters" }));
        }
      });
    }

    return { query, cancel, getState };
  }

  root.M1Request = { create };
})(globalThis);
