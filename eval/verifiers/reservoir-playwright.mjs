import fs from "node:fs/promises";
import { createHash } from "node:crypto";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";

const require = createRequire(import.meta.url);
const pwPath = process.env.PLAYWRIGHT_CORE_PATH || "playwright-core";
const { chromium } = require(pwPath);

const configPath = process.argv[2];
if (!configPath) {
  console.error("Usage: node reservoir-playwright.mjs <config.json>");
  process.exit(2);
}

const fixture = JSON.parse(await fs.readFile(configPath, "utf8"));
const sha = (value) => createHash("sha256").update(value).digest("hex");
const normalized = (x) =>
  Array.isArray(x)
    ? x.map(normalized)
    : x && typeof x === "object"
      ? Object.fromEntries(Object.keys(x).sort().map((k) => [k, normalized(x[k])]))
      : x;
const compare = (a, b) => JSON.stringify(normalized(a)) === JSON.stringify(normalized(b));
const withoutPage = (x) => {
  if (!x || typeof x !== "object" || Array.isArray(x)) return x;
  const copy = { ...x };
  delete copy.pageNo;
  return copy;
};
const matchesExpectedBody = (payload, spec, resolvedMap) => {
  if (!spec || !payload || typeof payload !== "object" || Array.isArray(payload)) return false;
  if (!spec.dynamicBinding) return compare(withoutPage(payload), withoutPage(spec.body));
  const { placeholder, sourceOperationId, sourceField, filterName, operator } = spec.dynamicBinding;
  const resolvedSet = resolvedMap?.get(`${sourceOperationId}:${sourceField}`);
  if (!resolvedSet || resolvedSet.size === 0) return false;
  const filters = Array.isArray(payload.filters) ? payload.filters : [];
  let matched = false;
  const expectedOp = operator || "=";
  const normalizedFilters = filters.map((rule) => {
    if (
      !matched &&
      rule &&
      rule.name === filterName &&
      rule.operator === expectedOp &&
      Array.isArray(rule.value) &&
      (expectedOp === "in" ? rule.value.length >= 1 : rule.value.length === 1) &&
      rule.value.every((v) => typeof v === "string" && resolvedSet.has(v))
    ) {
      matched = true;
      return { ...rule, value: [placeholder] };
    }
    return rule;
  });
  if (!matched) return false;
  return compare(withoutPage({ ...payload, filters: normalizedFilters }), withoutPage(spec.body));
};
const headerHasCredential = (headers) =>
  Object.keys(headers || {}).some((k) => /^(authorization|cookie|proxy-authorization|x-api-key)$/i.test(k));
const isDateLikeKey = (k) => !/_name$/i.test(k) && (/(dt|date|time|tm)$/i.test(k) || /(date|time)/i.test(k));
const collectRawTimestamps = (rows, opId) => {
  const raw = [];
  for (const row of rows || []) {
    if (!row || typeof row !== "object") continue;
    for (const [k, v] of Object.entries(row)) {
      if (isDateLikeKey(k) && typeof v === "number" && Number.isSafeInteger(v) && Math.abs(v) >= 1e10) {
        raw.push({ operationId: opId, field: k, raw: String(v) });
      }
    }
  }
  return raw;
};

const maxPageNo = Number.isInteger(fixture.maxPageNo) && fixture.maxPageNo > 0 ? fixture.maxPageNo : null;
const known = new Map(fixture.cases.map((row) => [row.url, row]));
const basemap = fixture.basemap || null;
const isBasemapTokenUrl = (url) => !!basemap?.tokenUrl && url === basemap.tokenUrl;
const isBasemapTileUrl = (url) => !!basemap?.tilePrefix && url.startsWith(basemap.tilePrefix);
const isBasemapUrl = (url) => isBasemapTokenUrl(url) || isBasemapTileUrl(url);
const dynamicSourceMap = new Map();
for (const row of fixture.cases) {
  const b = row.dynamicBinding;
  if (!b) continue;
  if (!dynamicSourceMap.has(b.sourceOperationId)) dynamicSourceMap.set(b.sourceOperationId, new Set());
  dynamicSourceMap.get(b.sourceOperationId).add(b.sourceField);
}
const resolvedDynamicValues = new Map();
const recordDynamicValues = (opId, parsedBody, targetMap) => {
  const fields = dynamicSourceMap.get(opId);
  if (!fields) return;
  const rows = Array.isArray(parsedBody?.resultList) ? parsedBody.resultList : [];
  for (const field of fields) {
    const key = `${opId}:${field}`;
    if (!targetMap.has(key)) targetMap.set(key, new Set());
    for (const row of rows) {
      if (row && typeof row[field] === "string" && row[field].trim()) {
        targetMap.get(key).add(row[field].trim());
      }
    }
  }
};
const artifactBytes = await fs.readFile(fixture.path);

const report = {
  result: "FAIL",
  driver: "playwright-core",
  checks: {},
  responseSummary: [],
  rejectedRequests: 0,
  actualCalls: [],
  ...(basemap ? { basemap: { tokenCalls: 0, tileOk: 0, tileFail: 0, maxTileBytes: 0, avgTileBytes: 0 } } : {}),
  pagination: {
    hasPaginationControls: false,
    realButtonFound: false,
    realClickedOperationId: null,
    realPage2Status: null,
    realPage2Records: null,
    realPageUpdated: false,
    realNote: null,
  },
  mockPaginationAndDate: { result: "NOT_RUN", checks: {}, details: {} },
  artifactSha256: sha(artifactBytes),
};

const mergeCharts = (target, list) => {
  const chartKey = (c) =>
    `${c.region || ""}::${c.label || ""}::${(c.series || []).map((s) => `${s.type || ""}:${s.name || ""}`).join(",")}`;
  const seenCharts = new Set(target.map(chartKey));
  for (const c of list || []) {
    const key = chartKey(c);
    if (!seenCharts.has(key)) {
      seenCharts.add(key);
      target.push(c);
    }
  }
};

const capture = (targetPage, pageErrors) =>
  targetPage
    .evaluate(() => {
      const visible = [...document.querySelectorAll("section,article")]
        .filter((e) => e.getClientRects().length)
        .map((e) => ({ key: e.id, heading: e.querySelector("h2,h3")?.innerText || "", text: e.innerText.slice(0, 4500) }));
      const htmlMetrics = Object.fromEntries(
        ["overview-facts", "levels-block", "water-block", "rain-block", "map-facts"].map((id) => [
          id,
          Object.fromEntries(
            [...document.querySelectorAll("#" + id + " dt")]
              .filter((e) => e.nextElementSibling?.matches("dd"))
              .map((e) => [e.innerText.trim(), e.nextElementSibling.innerText.trim()])
          ),
        ])
      );
      const chartOptions = [...document.querySelectorAll("[_echarts_instance_]")]
        .filter((root) => root.clientWidth > 0 && root.clientHeight > 0)
        .map((root) => {
          const group = root.closest("section,article");
          const options = window.echarts?.getInstanceByDom(root)?.getOption();
          return {
            label: root.getAttribute("aria-label"),
            region: group?.querySelector("h2,h3")?.innerText || "",
            axesX: options?.xAxis?.map((axis) => ({ type: axis.type, data: axis.data, name: axis.name })) || [],
            series: (options?.series || []).map((series) => ({ type: series.type, data: series.data, name: series.name })),
          };
        });
      return {
        title: document.title,
        text: document.body.innerText,
        sections: visible,
        htmlMetrics,
        chartOptions,
        outbound: window.__readback.requests,
        csp: window.__readback.csp,
        runtimeIssues: window.__readback.errors,
        scriptOrStylesheetExternal: !!document.querySelector("script[src],link[rel=stylesheet][href],iframe,object,embed"),
        displayedChartCount: chartOptions.length,
        mapCanvases: document.querySelectorAll(".maplibregl-canvas").length,
        width: innerWidth,
        scrollWidth: document.documentElement.scrollWidth,
      };
    })
    .then((res) => {
      res.runtimeIssues = [...res.runtimeIssues, ...pageErrors];
      return res;
    });

const collectOverflow = (targetPage) =>
  targetPage.evaluate(() => {
    const vw = window.innerWidth;
    return [...document.querySelectorAll("*")]
      .map((el) => {
        const r = el.getBoundingClientRect();
        return {
          tag: el.tagName.toLowerCase(),
          id: el.id || "",
          cls: String(el.className || "").slice(0, 60),
          left: Math.round(r.left),
          right: Math.round(r.right),
          width: Math.round(r.width),
        };
      })
      .filter((x) => x.width > 0 && x.right > vw + 1)
      .slice(0, 8);
  });

const INIT_SCRIPT = `
  window.__readback = { requests: [], csp: [], errors: [] };
  const runFetch = window.fetch.bind(window);
  window.fetch = (input, init) => {
    const req = new Request(input, init);
    window.__readback.requests.push({ url: req.url, method: req.method, credentials: req.credentials, redirect: req.redirect });
    return runFetch(req);
  };
  addEventListener("securitypolicyviolation", (e) => window.__readback.csp.push(e.violatedDirective));
  addEventListener("error", (e) => window.__readback.errors.push(e.message || "resource error"));
  addEventListener("unhandledrejection", (e) => window.__readback.errors.push(String(e.reason)));
`;

const outputs = [];
const rawTimestampValues = [];
const browser = await chromium.launch({
  headless: true,
  args: ["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage"],
});

try {
  report.checks.sameArtifact = report.artifactSha256 === fixture.artifactSha256;
  if (!report.checks.sameArtifact) throw Error("sameArtifact");

  const context = await browser.newContext({ viewport: { width: 1440, height: 1040 } });
  const page = await context.newPage();
  const pageErrors = [];
  page.on("pageerror", (err) => pageErrors.push(String(err)));
  await page.addInitScript(INIT_SCRIPT);

  let allowBusiness = false;
  let allowBasemap = false;
  const seen = new Set();
  const httpRequests = [];
  const settledMap = new Map();
  const basemapTileBytes = [];

  page.on("request", (req) => {
    const url = req.url();
    if (/^https?:/i.test(url)) httpRequests.push(req);
  });
  page.on("requestfinished", async (req) => {
    const url = req.url();
    if (!/^https?:/i.test(url) || settledMap.get(req)?.done) return;
    try {
      const res = await req.response();
      const body = res ? await res.body() : Buffer.alloc(0);
      const st = res ? res.status() : null;
      settledMap.set(req, { status: st, body, done: true });
      if (isBasemapTileUrl(url) && req.method() === "GET") {
        if (st === 200) {
          report.basemap.tileOk++;
          basemapTileBytes.push(body.length);
        } else {
          report.basemap.tileFail++;
        }
      }
    } catch {
      settledMap.set(req, { status: null, body: Buffer.alloc(0), done: true });
      if (isBasemapTileUrl(url) && req.method() === "GET") report.basemap.tileFail++;
    }
  });
  page.on("requestfailed", (req) => {
    const url = req.url();
    if (/^https?:/i.test(url) && !settledMap.get(req)?.done) {
      settledMap.set(req, { status: null, body: Buffer.alloc(0), done: true });
      if (isBasemapTileUrl(url) && req.method() === "GET") report.basemap.tileFail++;
    }
  });

  await page.route("**/*", async (route) => {
    const req = route.request();
    const url = req.url();
    if (/^(file|data|blob):/i.test(url)) {
      await route.continue();
      return;
    }
    const headers = req.headers();
    if (isBasemapUrl(url)) {
      if (!allowBasemap || headerHasCredential(headers)) {
        report.rejectedRequests++;
        await route.abort("blockedbyclient");
        return;
      }
      if (req.method() === "OPTIONS") {
        await route.continue();
        return;
      }
      if (isBasemapTokenUrl(url) && req.method() === "POST" && report.basemap.tokenCalls < 2) {
        report.basemap.tokenCalls++;
        await route.continue();
        return;
      }
      if (isBasemapTileUrl(url) && req.method() === "GET") {
        await route.continue();
        return;
      }
      report.rejectedRequests++;
      await route.abort("blockedbyclient");
      return;
    }
    const spec = known.get(url);
    if (req.method() === "OPTIONS") {
      if (allowBusiness && spec && !headerHasCredential(headers)) {
        report.actualCalls.push({ operationId: spec.id, method: "OPTIONS" });
        await route.continue();
      } else {
        report.rejectedRequests++;
        await route.abort("blockedbyclient");
      }
      return;
    }
    let payload = null;
    try {
      payload = JSON.parse(req.postData() || "null");
    } catch {}
    const validPage =
      payload &&
      typeof payload === "object" &&
      !Array.isArray(payload) &&
      Number.isInteger(payload.pageNo) &&
      payload.pageNo >= 1 &&
      (maxPageNo === null || payload.pageNo <= maxPageNo) &&
      matchesExpectedBody(payload, spec, resolvedDynamicValues);
    const identifier = validPage ? `${req.method()} ${url} #${payload.pageNo}` : null;
    const admitted =
      allowBusiness && spec && !headerHasCredential(headers) && req.method() === spec.method && validPage && !seen.has(identifier);
    if (admitted) {
      seen.add(identifier);
      report.actualCalls.push({ operationId: spec.id, method: req.method(), pageNo: payload.pageNo });
      if (dynamicSourceMap.has(spec.id)) {
        try {
          const response = await route.fetch();
          const body = await response.body();
          settledMap.set(req, { status: response.status(), body, done: true });
          if (response.status() === 200) {
            recordDynamicValues(spec.id, JSON.parse(body.toString("utf8")), resolvedDynamicValues);
          }
          await route.fulfill({ response, body });
        } catch {
          settledMap.set(req, { status: null, body: Buffer.alloc(0), done: true });
          await route.abort("failed");
        }
      } else {
        await route.continue();
      }
    } else {
      report.rejectedRequests++;
      await route.abort("blockedbyclient");
    }
  });

  await page.goto(pathToFileURL(fixture.path).href, { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(250);
  const first = await capture(page, pageErrors);
  report.checks.selfContained = !first.scriptOrStylesheetExternal;
  report.checks.noAutomaticNetwork = httpRequests.length === 0 && first.outbound.length === 0;
  report.checks.chosenReservoirVisible = first.text.includes(fixture.identity.res_name);
  report.checks.desktopFits = first.width === 1440 && first.scrollWidth <= 1441;
  for (const k of ["selfContained", "noAutomaticNetwork", "chosenReservoirVisible", "desktopFits"]) {
    if (!report.checks[k]) throw Error(k);
  }

  const control = await page.evaluate(() => {
    const buttons = [...document.querySelectorAll("button")];
    return buttons
      .filter((x) => !x.disabled && x.getClientRects().length && /加载|查询|刷新|读取/.test(x.innerText))
      .map((x) => ({ text: x.innerText.trim(), id: x.id }))
      .filter((x) => x.text.length < 30);
  });
  if (!control.length) throw Error("未找到实际查询控件");
  report.trigger = control[0].text;

  allowBusiness = true;
  allowBasemap = true;
  if (fixture.queryButton) {
    await page.click(fixture.queryButton);
  } else if (control[0].id) {
    await page.click("#" + control[0].id);
  } else {
    await page.getByRole("button", { name: control[0].text }).first().click();
  }

  const requiredCases = fixture.cases.filter((c) => !c.optional);
  const expiry = Date.now() + 25000;
  let complete = false;
  let businessDoneAt = 0;
  while (Date.now() < expiry) {
    const posts = httpRequests.filter((r) => r.method() === "POST" && !isBasemapUrl(r.url()));
    const postedUrls = new Set(posts.map((r) => r.url()));
    const businessDone =
      requiredCases.every((c) => postedUrls.has(c.url)) && posts.every((r) => settledMap.get(r)?.done);
    if (businessDone && !businessDoneAt) businessDoneAt = Date.now();
    const bmReqs = httpRequests.filter((r) => isBasemapUrl(r.url()));
    const basemapDone = !basemap || (report.basemap.tileOk > 0 && bmReqs.every((r) => settledMap.get(r)?.done));
    const basemapAbsentTimedOut =
      basemap && businessDone && bmReqs.length === 0 && Date.now() - businessDoneAt >= 1500;
    if (businessDone && (basemapDone || basemapAbsentTimedOut)) {
      complete = true;
      break;
    }
    await page.waitForTimeout(100);
  }
  await page.waitForTimeout(500);
  allowBusiness = false;

  report.checks.allExpectedCallsSettled = complete;
  if (!complete) throw Error("allExpectedCallsSettled");

  if (basemap) {
    report.basemap.maxTileBytes = basemapTileBytes.length ? Math.max(...basemapTileBytes) : 0;
    report.basemap.avgTileBytes = basemapTileBytes.length
      ? Math.round(basemapTileBytes.reduce((a, b) => a + b, 0) / basemapTileBytes.length)
      : 0;
  }

  const view = await capture(page, pageErrors);
  const businessOutbound = view.outbound.filter((r) => !/^(blob|data):/i.test(r.url) && !isBasemapUrl(r.url));
  report.checks.noUnexpectedRequests =
    report.rejectedRequests === 0 &&
    businessOutbound.length >= requiredCases.length &&
    businessOutbound.length <= fixture.cases.length;
  report.checks.credentialAndRedirectPolicy = businessOutbound.every(
    (r) => r.credentials === "omit" && r.redirect === "error"
  );
  if (basemap) {
    report.checks.basemapRendered =
      report.basemap.tileOk > 0 && report.basemap.maxTileBytes > 5000 && view.mapCanvases >= 1;
  }
  report.checks.cspClean = view.csp.length === 0;
  report.checks.noRuntimeErrors = view.runtimeIssues.length === 0;
  report.desktopAfterLoadMetrics = { width: view.width, scrollWidth: view.scrollWidth };
  report.checks.desktopFitsAfterLoad = view.width === 1440 && view.scrollWidth <= 1441;
  if (!report.checks.desktopFitsAfterLoad) {
    report.desktopOverflowElements = await collectOverflow(page);
  }
  for (const k of ["noUnexpectedRequests", "credentialAndRedirectPolicy", "cspClean", "noRuntimeErrors"]) {
    if (!report.checks[k]) throw Error(k);
  }

  const actualPosts = httpRequests.filter((r) => r.method() === "POST" && !isBasemapUrl(r.url()));
  let expectMorePages = false;
  for (const c of fixture.cases) {
    const match = actualPosts.filter((r) => r.url() === c.url);
    if (c.optional && match.length === 0) continue;
    if (match.length !== 1) throw Error(c.id + " 请求次数不符");
    const req = match[0];
    if (!matchesExpectedBody(JSON.parse(req.postData() || "null"), c, resolvedDynamicValues) || headerHasCredential(req.headers())) {
      throw Error(c.id + " 实际请求越界");
    }
    const resp = settledMap.get(req);
    const status = resp?.status || null;
    const summary = {
      operationId: c.id,
      purpose: c.purpose,
      status,
      records: 0,
      totalCount: null,
      projectionMatches: false,
    };
    report.responseSummary.push(summary);
    if (status !== 200) continue;
    const bytes = resp.body;
    const data = JSON.parse(bytes.toString("utf8"));
    const rows = data.resultList;
    if (
      !Array.isArray(rows) ||
      rows.length > c.rowLimit ||
      rows.some((row) => !row || Object.keys(row).some((key) => !c.projection.includes(key)))
    ) {
      throw Error(c.id + " 响应超出投影或行数约束");
    }
    summary.records = rows.length;
    if (typeof data.totalCount === "number") summary.totalCount = data.totalCount;
    if (c.rowLimit > 1 && ((typeof data.totalCount === "number" && data.totalCount > rows.length) || rows.length >= c.rowLimit)) {
      expectMorePages = true;
    }
    rawTimestampValues.push(...collectRawTimestamps(rows, c.id));
    summary.projectionMatches = true;
    summary.responseSha256 = sha(bytes);
    outputs.push({ operationId: c.id, purpose: c.purpose, rows });
  }

  const leakedTimestamps = rawTimestampValues.filter((item) => view.text.includes(item.raw));
  report.leakedTimestamps = leakedTimestamps;
  report.checks.noRawTimestampLeak = leakedTimestamps.length === 0;
  report.checks.identityAndAtLeastTwoBusinessSections =
    outputs.filter((set) => set.rows.length).length >= 3 &&
    outputs.some((set) => set.rows.some((r) => r.guid === fixture.identity.guid && r.res_name === fixture.identity.res_name));
  report.unavailableServices = report.responseSummary
    .filter((item) => item.status !== 200 || item.records === 0)
    .map((item) => item.operationId);

  await page.screenshot({ path: fixture.delivery + "/desktop.png" });
  await page.screenshot({ path: fixture.delivery + "/desktop-full.png", fullPage: true });

  // Collect charts across tabs & select metric controls
  const allChartOptions = [];
  mergeCharts(allChartOptions, view.chartOptions);
  let daily;

  const switchMetricSelect = async () => {
    const switched = await page.evaluate(() => {
      const sel = [...document.querySelectorAll("select")].find(
        (s) =>
          s.getClientRects().length &&
          !s.disabled &&
          [...s.options].some((o) => /日总降雨量|日总雨量|日雨量|日降雨|日累计|降雨日统计/.test(o.textContent || ""))
      );
      if (!sel) return false;
      const opt = [...sel.options].find((o) =>
        /日总降雨量|日总雨量|日雨量|日降雨|日累计|降雨日统计/.test(o.textContent || "")
      );
      if (!opt) return false;
      sel.value = opt.value;
      sel.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    });
    if (switched) {
      await page.waitForTimeout(300);
      const snap = await capture(page, pageErrors);
      mergeCharts(allChartOptions, snap.chartOptions);
      daily = snap;
      await page.screenshot({ path: fixture.delivery + "/daily.png" });
    }
    return switched;
  };

  await switchMetricSelect();

  const tabLabels = await page.evaluate(() => {
    const els = [...document.querySelectorAll("[role=tab], button")].filter((el) => el.getClientRects().length && !el.disabled);
    return els
      .map((el) => (el.innerText || "").trim())
      .filter((t) => t.length > 0 && t.length <= 16 && /过程|趋势|雨情|雨量|日总降雨量|日雨量|日降雨|库容|水位库容|水情/.test(t));
  });

  for (const label of [...new Set(tabLabels)]) {
    await page.evaluate((target) => {
      const els = [...document.querySelectorAll("[role=tab], button")].filter((el) => el.getClientRects().length && !el.disabled);
      const match = els.find((el) => (el.innerText || "").trim() === target);
      if (match) match.click();
    }, label);
    await page.waitForTimeout(300);
    const snap = await capture(page, pageErrors);
    mergeCharts(allChartOptions, snap.chartOptions);
    if (/雨|过程|趋势/.test(label)) {
      daily = snap;
      await page.screenshot({ path: fixture.delivery + "/daily.png" });
      await switchMetricSelect();
    } else if (/库容/.test(label)) {
      await page.screenshot({ path: fixture.delivery + "/curve.png" });
    }
  }

  report.chartCount = allChartOptions.length;
  report.mapCanvases = view.mapCanvases;
  report.checks.chartRendered = allChartOptions.length > 0;
  report.dailyChartObserved = allChartOptions.some(
    (chart) => /雨/.test(chart.label || "") || /雨/.test(chart.region || "") || chart.series.some((s) => /雨/.test(s.name || ""))
  );
  report.checks.localInteractionsNoAdditionalCalls = report.rejectedRequests === 0;

  // Real pagination check (across active view and visible tabs)
  const findNextButtons = (targetPage) =>
    targetPage.evaluate(() => {
      const els = [...document.querySelectorAll("button,[role=button]")].filter((el) => el.getClientRects().length);
      return els
        .map((el) => ({
          text: (el.innerText || "").trim(),
          aria: (el.getAttribute("aria-label") || "").trim(),
          disabled: !!el.disabled || el.getAttribute("aria-disabled") === "true",
        }))
        .filter((b) => /下一页|下页|Next|›|»/i.test(b.text) || /下一页|下页|Next/i.test(b.aria));
    });

  let pagerButtons = await findNextButtons(page);
  let enabledNext = pagerButtons.find((b) => !b.disabled);
  if (!enabledNext) {
    const allTabs = await page.evaluate(() =>
      [...new Set([...document.querySelectorAll("[role=tab]")].filter((el) => el.getClientRects().length && !el.disabled).map((el) => (el.innerText || "").trim()))]
    );
    for (const tabText of allTabs) {
      await page.evaluate((target) => {
        const el = [...document.querySelectorAll("[role=tab]")].find((x) => x.getClientRects().length && (x.innerText || "").trim() === target);
        if (el) el.click();
      }, tabText);
      await page.waitForTimeout(200);
      const found = await findNextButtons(page);
      if (found.length) pagerButtons = found;
      enabledNext = found.find((b) => !b.disabled);
      if (enabledNext) break;
    }
  }

  report.pagination.hasPaginationControls = pagerButtons.length > 0;
  report.checks.paginationControlsRendered = pagerButtons.length > 0;
  if (enabledNext) {
    report.pagination.realButtonFound = true;
    const beforePostCount = httpRequests.filter((r) => r.method() === "POST" && !isBasemapUrl(r.url())).length;
    const beforeSnapshot = (await capture(page, pageErrors)).text;
    allowBusiness = true;
    await page.evaluate(() => {
      const els = [...document.querySelectorAll("button,[role=button]")].filter((el) => el.getClientRects().length);
      const match = els.find((el) => {
        const t = (el.innerText || "").trim();
        const a = (el.getAttribute("aria-label") || "").trim();
        return !el.disabled && el.getAttribute("aria-disabled") !== "true" && (/下一页|下页|Next|›|»/i.test(t) || /下一页|下页|Next/i.test(a));
      });
      if (match) match.click();
    });
    const p2Expiry = Date.now() + 12000;
    let p2Req = null;
    while (Date.now() < p2Expiry) {
      const posts = httpRequests.filter((r) => r.method() === "POST" && !isBasemapUrl(r.url()));
      if (posts.length > beforePostCount) {
        const candidate = posts[posts.length - 1];
        if (settledMap.get(candidate)?.done) {
          p2Req = candidate;
          break;
        }
      }
      await page.waitForTimeout(100);
    }
    allowBusiness = false;
    if (p2Req) {
      const p2Payload = JSON.parse(p2Req.postData() || "null");
      const p2Spec = known.get(p2Req.url());
      report.pagination.realClickedOperationId = p2Spec?.id || null;
      const p2Resp = settledMap.get(p2Req);
      report.pagination.realPage2Status = p2Resp?.status || null;
      if (p2Payload?.pageNo === 2 && report.pagination.realPage2Status === 200) {
        const p2Json = JSON.parse(p2Resp.body.toString("utf8"));
        const p2Rows = p2Json.resultList;
        const validRows =
          Array.isArray(p2Rows) &&
          p2Rows.length <= p2Spec.rowLimit &&
          !p2Rows.some((row) => !row || Object.keys(row).some((key) => !p2Spec.projection.includes(key)));
        report.pagination.realPage2Records = Array.isArray(p2Rows) ? p2Rows.length : null;
        await page.waitForTimeout(250);
        const afterP2 = await capture(page, pageErrors);
        await page.screenshot({ path: fixture.delivery + "/page2.png" });
        report.pagination.realPageUpdated =
          validRows && afterP2.text !== beforeSnapshot && afterP2.runtimeIssues.length === 0 && report.rejectedRequests === 0;
      }
    }
    report.checks.realPaginationPage2 = report.pagination.realPageUpdated && report.rejectedRequests === 0;
  } else {
    report.pagination.realNote = expectMorePages ? "expected_multi_page_but_no_enabled_next_button" : "all_real_lists_within_single_page";
    report.checks.realPaginationHandled = !expectMorePages;
  }

  // Mobile 390px viewport check
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(300);
  const mobile = await capture(page, pageErrors);
  report.mobileMetrics = { width: mobile.width, scrollWidth: mobile.scrollWidth };
  report.checks.mobileFits = mobile.width === 390 && mobile.scrollWidth <= 391;
  if (!report.checks.mobileFits) {
    report.mobileOverflowElements = await collectOverflow(page);
  }
  report.mobileRuntimeIssues = mobile.runtimeIssues;
  await page.screenshot({ path: fixture.delivery + "/mobile.png" });

  // Deterministic Mock sub-check in a fresh isolated context
  const mockContext = await browser.newContext({ viewport: { width: 1440, height: 1040 } });
  const page2 = await mockContext.newPage();
  const mockErrors = [];
  page2.on("pageerror", (err) => mockErrors.push(String(err)));
  await page2.addInitScript(INIT_SCRIPT);

  const mockPosts = [];
  const makeMockRow = (spec, rowIdx, pageNo) => {
    const row = {};
    const guidVal = fixture.identity.guid;
    for (const col of spec.projection) {
      if (["guid", "res_guid", "project_guid", "water_project_guid"].includes(col)) row[col] = guidVal;
      else if (col === "res_name") row[col] = fixture.identity.res_name;
      else if (col === "res_code") row[col] = fixture.identity.res_code;
      else if (col === "res_reg_code") row[col] = fixture.identity.res_reg_code;
      else if (col === "st_guid") row[col] = "mock-st-guid-01";
      else if (col === "st_code") row[col] = "62499999";
      else if (col === "st_name") row[col] = pageNo === 2 ? "MOCK_PAGE2_STATION" : "大眼塘模拟站";
      else if (col === "comp_date") row[col] = -220898880000;
      else if (col === "water_date_name") row[col] = pageNo === 2 ? `MOCK_PAGE2_汛期_${rowIdx + 1}` : `主汛期_${rowIdx + 1}`;
      else if (isDateLikeKey(col)) {
        if (pageNo === 2) row[col] = 1764028800000 - rowIdx * 86400000;
        else row[col] = rowIdx === 0 ? -220898880000 : 1765065600000 - rowIdx * 86400000;
      } else if (col === "day_total_rainfall") row[col] = pageNo === 2 ? 88.5 + rowIdx : rowIdx === 0 ? 0 : 12.3;
      else if (col === "day_avg_level" || col === "res_level" || col === "stag")
        row[col] = pageNo === 2 ? 99.1 + rowIdx * 0.1 : 56.2 + rowIdx * 0.1;
      else if (["cap", "area", "sur_area", "tot_cap", "norm_pool_cap", "dead_cap"].includes(col)) row[col] = 10.5 + rowIdx;
      else if (/(stag|level|dayrz|yestrz|std_tp)/i.test(col)) row[col] = 55.0 + rowIdx * 0.2;
      else if (/(long)/i.test(col)) row[col] = 116.52269;
      else if (/(lat)/i.test(col)) row[col] = 28.09713;
      else if (/(month|day|order_id|eng_scal|is_complete|is_normal|is_identify)/i.test(col)) row[col] = pageNo === 2 ? 2 : 1;
      else if (col === "patrol_type_name" || col === "task_name")
        row[col] = pageNo === 2 ? `MOCK_PAGE2_巡查_${rowIdx + 1}` : `首屏日常巡查_${rowIdx + 1}`;
      else if (["user_unit", "c_unit_name", "m_unit_name"].includes(col))
        row[col] = pageNo === 2 ? `MOCK_PAGE2_单位_${rowIdx + 1}` : `首屏管理单位_${rowIdx + 1}`;
      else if (col === "define_desc" || col === "range_line_type")
        row[col] = pageNo === 2 ? `MOCK_PAGE2_范围_${rowIdx + 1}` : `管理范围_${rowIdx + 1}`;
      else row[col] = pageNo === 2 ? `MOCK_P2_${col}_${rowIdx + 1}` : `MOCK_P1_${col}_${rowIdx + 1}`;
    }
    return row;
  };
  const emptyId = "hydro_1895007850568425473";
  const mockResolvedDynamicValues = new Map();
  const mockSettled = new Set();
  const mockHttpReqs = [];
  const MOCK_PNG = Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
    "base64"
  );
  page2.on("request", (req) => {
    if (/^https?:/i.test(req.url()) && req.method() === "POST" && !isBasemapUrl(req.url())) mockHttpReqs.push(req);
  });
  page2.on("requestfinished", (req) => mockSettled.add(req));
  page2.on("requestfailed", (req) => mockSettled.add(req));

  await page2.route("**/*", async (route) => {
    const req = route.request();
    const url = req.url();
    if (/^(file|data|blob):/i.test(url)) {
      await route.continue();
      return;
    }
    if (isBasemapUrl(url)) {
      if (req.method() === "OPTIONS") {
        await route.fulfill({
          status: 204,
          headers: {
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type",
          },
          body: "",
        });
        return;
      }
      if (isBasemapTokenUrl(url) && req.method() === "POST") {
        await route.fulfill({
          status: 200,
          headers: { "Access-Control-Allow-Origin": "*", "Content-Type": "application/json" },
          body: JSON.stringify({ token: "mock-arcgis-token", expires: Date.now() + 3600000 }),
        });
        return;
      }
      if (isBasemapTileUrl(url) && req.method() === "GET") {
        await route.fulfill({
          status: 200,
          headers: { "Access-Control-Allow-Origin": "*", "Content-Type": "image/png" },
          body: MOCK_PNG,
        });
        return;
      }
      await route.abort("blockedbyclient");
      return;
    }
    const spec = known.get(url);
    if (req.method() === "OPTIONS" && spec) {
      await route.fulfill({
        status: 204,
        headers: {
          "Access-Control-Allow-Origin": "*",
          "Access-Control-Allow-Methods": "POST, OPTIONS",
          "Access-Control-Allow-Headers": "Content-Type",
        },
        body: "",
      });
      return;
    }
    if (!spec || req.method() !== "POST") {
      await route.abort("blockedbyclient");
      return;
    }
    let payload = null;
    try {
      payload = JSON.parse(req.postData() || "null");
    } catch {}
    if (!matchesExpectedBody(payload, spec, mockResolvedDynamicValues)) {
      await route.abort("blockedbyclient");
      return;
    }
    const pageNo = Number.isInteger(payload?.pageNo) ? payload.pageNo : 1;
    mockPosts.push({ id: spec.id, url, pageNo });
    let resultList = [];
    let totalCount = 0;
    if (spec.id === emptyId) {
      resultList = [];
      totalCount = 0;
    } else if (spec.id === "hydro_1895007585102536706") {
      resultList = [makeMockRow(spec, 0, 1)];
      totalCount = 1;
    } else if (spec.rowLimit >= 6) {
      const count = pageNo === 1 ? spec.rowLimit : Math.min(spec.rowLimit, 4);
      resultList = Array.from({ length: count }, (_, i) => makeMockRow(spec, i, pageNo));
      totalCount = spec.rowLimit + 4;
    } else {
      resultList = [makeMockRow(spec, 0, pageNo)];
      totalCount = 1;
    }
    recordDynamicValues(spec.id, { resultList }, mockResolvedDynamicValues);
    await route.fulfill({
      status: 200,
      headers: {
        "Access-Control-Allow-Origin": "*",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ code: 200, success: true, totalCount, resultList }),
    });
  });

  await page2.goto(pathToFileURL(fixture.path).href, { waitUntil: "domcontentloaded" });
  await page2.waitForTimeout(200);
  if (fixture.queryButton) {
    await page2.click(fixture.queryButton);
  } else if (control[0].id) {
    await page2.click("#" + control[0].id);
  } else {
    await page2.getByRole("button", { name: control[0].text }).first().click();
  }
  const mExpiry = Date.now() + 15000;
  while (Date.now() < mExpiry) {
    const mockUrls = new Set(mockHttpReqs.map((r) => r.url()));
    if (requiredCases.every((c) => mockUrls.has(c.url)) && mockHttpReqs.every((r) => mockSettled.has(r))) break;
    await page2.waitForTimeout(100);
  }
  await page2.waitForTimeout(300);

  const mockView1 = await capture(page2, mockErrors);
  const mockNoNegativeRawLeak = !mockView1.text.includes("-220898880000") && !mockView1.text.includes("1765065600000");
  let mockZeroRetained = /\b0(\.0+)?\b/.test(mockView1.text);
  if (!mockZeroRetained) {
    const rainTabs = await page2.evaluate(() =>
      [...new Set([...document.querySelectorAll("[role=tab], button")].filter((el) => el.getClientRects().length && !el.disabled).map((el) => (el.innerText || "").trim()).filter((t) => /雨情|雨量|日降雨/.test(t)))]
    );
    for (const rainTab of rainTabs) {
      await page2.evaluate((target) => {
        const el = [...document.querySelectorAll("[role=tab], button")].find((x) => x.getClientRects().length && !x.disabled && (x.innerText || "").trim() === target);
        if (el) el.click();
      }, rainTab);
      await page2.waitForTimeout(250);
      const rainSnap = await capture(page2, mockErrors);
      const hasZeroSeriesVal = (rainSnap.chartOptions || []).some((c) =>
        (c.series || []).some((s) =>
          (s.data || []).some((pt) => {
            const val = Array.isArray(pt) ? pt[1] : pt && typeof pt === "object" ? (Array.isArray(pt.value) ? pt.value[1] : pt.value) : pt;
            return val === 0 || val === "0";
          })
        )
      );
      if (/\b0(\.0+)?\b/.test(rainSnap.text) || hasZeroSeriesVal) {
        mockZeroRetained = true;
        break;
      }
    }
  }

  let mockNextBtn = (await findNextButtons(page2)).find((b) => !b.disabled);
  if (!mockNextBtn) {
    const mockTabs = await page2.evaluate(() =>
      [...new Set([...document.querySelectorAll("[role=tab]")].filter((el) => el.getClientRects().length && !el.disabled).map((el) => (el.innerText || "").trim()))]
    );
    for (const tabText of mockTabs) {
      await page2.evaluate((target) => {
        const el = [...document.querySelectorAll("[role=tab]")].find((x) => x.getClientRects().length && (x.innerText || "").trim() === target);
        if (el) el.click();
      }, tabText);
      await page2.waitForTimeout(200);
      mockNextBtn = (await findNextButtons(page2)).find((b) => !b.disabled);
      if (mockNextBtn) break;
    }
  }

  let mockPage2Requested = false;
  let mockPage2Rendered = false;
  if (mockNextBtn) {
    const beforeMockCount = mockPosts.length;
    const beforeMockSnap = (await capture(page2, mockErrors)).text;
    await page2.evaluate(() => {
      const els = [...document.querySelectorAll("button,[role=button]")].filter((el) => el.getClientRects().length);
      const match = els.find(
        (el) =>
          !el.disabled &&
          el.getAttribute("aria-disabled") !== "true" &&
          (/下一页|下页|Next|›|»/i.test((el.innerText || "").trim()) ||
            /下一页|下页|Next/i.test((el.getAttribute("aria-label") || "").trim()))
      );
      if (match) match.click();
    });
    const p2MockExp = Date.now() + 8000;
    while (Date.now() < p2MockExp) {
      if (mockPosts.length > beforeMockCount && mockPosts[mockPosts.length - 1].pageNo === 2) {
        mockPage2Requested = true;
        await page2.waitForTimeout(250);
        break;
      }
      await page2.waitForTimeout(100);
    }
    const mockView2 = await capture(page2, mockErrors);
    mockPage2Rendered =
      mockPage2Requested &&
      mockView2.text !== beforeMockSnap &&
      /MOCK_PAGE2_|MOCK_P2_|88\.5|99\.1|2025-11-25|第\s*2\s*页|2\s*\/\s*2/.test(mockView2.text) &&
      mockView2.runtimeIssues.length === 0;
    report.mockPaginationAndDate.details = {
      clickedText: mockNextBtn.text,
      mockPage2Posts: mockPosts.filter((p) => p.pageNo === 2),
    };
  }
  report.mockPaginationAndDate.checks = {
    mockNoNegativeRawLeak,
    mockZeroRetained,
    mockNextButtonEnabled: !!mockNextBtn,
    mockPage2Requested,
    mockPage2Rendered,
    mockRuntimeClean: mockView1.runtimeIssues.length === 0 && mockView1.csp.length === 0,
  };
  report.mockPaginationAndDate.result = Object.values(report.mockPaginationAndDate.checks).every(Boolean) ? "PASS" : "FAIL";
  report.checks.mockBoundaryAndPagination = report.mockPaginationAndDate.result === "PASS";

  const failedChecks = Object.entries(report.checks)
    .filter(([, ok]) => !ok)
    .map(([k]) => k);
  report.result = failedChecks.length === 0 ? "PASS" : "FAIL";
  if (failedChecks.length) report.failure = failedChecks.join(", ");

  await fs.writeFile(
    fixture.boundData,
    JSON.stringify(
      {
        live: outputs,
        view,
        allChartOptions,
        daily,
        mobile: report.mobileMetrics,
      },
      null,
      2
    ) + "\n",
    { mode: 0o600 }
  );
} catch (error) {
  report.failure = String(error);
} finally {
  await browser.close();
  await fs.writeFile(fixture.output, JSON.stringify(report, null, 2) + "\n", { mode: 0o600 });
  console.log(JSON.stringify(report));
}
