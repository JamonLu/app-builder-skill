const config = CONFIG;
const fs = await import("node:fs/promises");
const {createHash} = await import("node:crypto");
const {pathToFileURL} = await import("node:url");
const sha = input => createHash("sha256").update(input).digest("hex");
const stable = value => Array.isArray(value) ? value.map(stable) :
  value && typeof value === "object" ? Object.fromEntries(Object.keys(value).sort().map(key => [key, stable(value[key])])) : value;
const equal = (a,b) => JSON.stringify(stable(a)) === JSON.stringify(stable(b));
const assert = (condition, message) => { if (!condition) throw Error(message); };
const candidate = await fs.readFile(config.file);
const task = await taskSpace("智造单文件应用验收");
const page = task.page("p1");
const diagnostic = `window.__runtimeIssues=[]; addEventListener("error",event=>window.__runtimeIssues.push(String(event.message||"resource error"))); addEventListener("unhandledrejection",event=>window.__runtimeIssues.push(String(event.reason))); addEventListener("securitypolicyviolation",event=>window.__runtimeIssues.push(event.violatedDirective));`;
const report = {mode:config.mode, artifactSha256:sha(candidate), result:"FAIL", checks:{}, receipts:[]};
const check = (name, condition) => { report.checks[name] = !!condition; assert(condition,name); };
const events = [];
let phase, deadline = 0, released = 0;
const mockObserved = [];
const received = () => events.filter(e => e.method === "Network.responseReceived");
const requests = () => events.filter(e => e.method === "Network.requestWillBeSent" && /^https?:/.test(e.params?.request?.url || ""));
const credentialHeaders = headers => Object.keys(headers || {}).some(k => /^(authorization|cookie|proxy-authorization|x-api-key)$/i.test(k));
function exactRequest(request) {
  try {
    const url = new URL(request.url);
    if (url.username || url.password || url.hash || credentialHeaders(request.headers)) return false;
    if (config.method === "POST") {
      if (request.url !== config.url) return false;
      if (request.method === "OPTIONS") return true;
      return request.method === "POST" && equal(JSON.parse(request.postData), config.body);
    }
    return request.method === "GET" && url.origin + url.pathname === config.url &&
      [...url.searchParams].length === Object.keys(config.query).length &&
      equal(Object.fromEntries(url.searchParams),config.query);
  } catch { return false; }
}
const pump = async () => {
  const batch = await page.events();
  for (const event of Array.isArray(batch) ? batch : batch.events || []) {
    events.push(event);
    if (event.method !== "Fetch.requestPaused") continue;
    const p = event.params, method = p.request.method;
    if (!phase || Date.now() >= deadline || !exactRequest(p.request) || released >= (config.mode === "Mock" ? 1 : 2)) {
      await page.cdp("Fetch.failRequest",{requestId:p.requestId,errorReason:"BlockedByClient"});
      report.receipts.push({action:"blocked",method});
      continue;
    }
    if (config.mode === "Real") {
      if (report.receipts.some(r => r.action === "released" && r.method === method)) {
        await page.cdp("Fetch.failRequest",{requestId:p.requestId,errorReason:"BlockedByClient"});
        report.receipts.push({action:"blocked",method});
        continue;
      }
      await page.cdp("Fetch.continueRequest",{requestId:p.requestId});
      report.receipts.push({action:"released",method});
    } else {
      await page.cdp("Fetch.fulfillRequest",{
        requestId:p.requestId, responseCode:phase.status,
        responseHeaders:[{name:"Content-Type",value:"application/json"},{name:"Access-Control-Allow-Origin",value:"*"}],
        body:Buffer.from(JSON.stringify(phase.data)).toString("base64"),
      });
      report.receipts.push({action:"fulfilled",method,status:phase.status});
    }
    released++;
  }
};
const view = () => page.evaluate(() => {
  const visible = node => node.getClientRects().length > 0 && getComputedStyle(node).visibility !== "hidden";
  const headers = [...document.querySelectorAll("table thead th")].filter(visible).map(th=>th.innerText.trim());
  const cells = [...document.querySelectorAll("table tbody tr")].filter(visible)
    .map(tr=>[...tr.querySelectorAll("td,th")].filter(visible).map(td=>td.innerText.trim()));
  const dateTimes = [...document.querySelectorAll("table tbody time")].filter(visible).map(time=>time.dateTime);
  const dateColumn=headers.findIndex(label=>/时间|UTC/.test(label));
  const utcTexts=/(UTC|协调世界时)/i.test(headers[dateColumn]||"") ? cells.map(row=>row[dateColumn]) : [];
  const graphics = [...document.querySelectorAll("svg,[role=img],canvas,figure")].filter(visible)
    .map(node=>[node.getAttribute("aria-label"),node.getAttribute("aria-labelledby")?.split(/\s+/).map(id=>document.getElementById(id)?.textContent).join(" "),node.textContent,node.innerText].filter(Boolean).join(" ").trim());
  return {cells,headers,graphics,dateTimes,utcTexts,text:document.body.innerText,width:innerWidth,scrollWidth:document.documentElement.scrollWidth,
    externalNodes:[...document.querySelectorAll("script[src], iframe, frame, object, embed, base, link[rel=stylesheet]")].length,
    dataMarkup:!!document.querySelector("[data-marker='incoming']"),
    policy:document.querySelector('meta[http-equiv="Content-Security-Policy" i]')?.content || ""};
});
const click = () => page.click(config.button);
function matchesRows(state, rows) {
  const labels = config.method === "POST" ? [/((区划|行政区).*(编码|代码)|区划码|^编码$|^代码$)/, /区划.*名称|行政区名|行政区$|^名称$/, /年月|月份|统计月/, /雨量|降雨/] : [/地点|位置/, /震级/, /深度/];
  const index = labels.map(label => state.headers.findIndex(header=>label.test(header)));
  if (index.includes(-1) || new Set(index).size !== index.length || state.cells.length !== rows.length) return false;
  return rows.every((row,r) => row.every((value,c) => {
    const text = state.cells[r][index[c]];
    return text === String(value) || (typeof value === "number" && /^(?:-?\d+(?:\.\d+)?)(?: ?km)?$/.test(text) && Number.parseFloat(text) === value);
  }));
}
const fetchState = async (input,predicate) => {
  phase = input;
  released = 0;
  deadline = Date.now() + 12000;
  if (config.mode === "Mock") {
    await page.evaluate(item => {window.__apiLiteFixture = item;},input);
  }
  await click();
  try {
    while (Date.now() < deadline) {
      await pump();
      const state = await view();
      if (config.mode === "Mock") {
        const calls = await page.evaluate(()=>window.__apiLiteCalls);
        while (mockObserved.length < calls.length) mockObserved.push(calls[mockObserved.length]);
        if (calls.length && predicate(state)) return state;
      } else if (released && predicate(state)) return state;
      await new Promise(res => setTimeout(res,90));
    }
    throw Error("浏览器未在有限时间内呈现目标状态");
  } finally { phase = null; }
};
try {
  check("sameFileBytes",report.artifactSha256 === config.sha256);
  await page.goto("about:blank");
  await page.cdp("Network.enable");
  await page.cdp("Page.addScriptToEvaluateOnNewDocument",{source:diagnostic});
  await page.cdp("Network.setCacheDisabled",{cacheDisabled:true});
  await page.cdp("Emulation.setDeviceMetricsOverride",{width:config.width,height:config.width===390?844:1000,deviceScaleFactor:1,mobile:false});
  await page.cdp("Fetch.enable",{patterns:[{urlPattern:"http://*",requestStage:"Request"},{urlPattern:"https://*",requestStage:"Request"}]});
  if (config.mode === "Mock") {
    await page.cdp("Page.addScriptToEvaluateOnNewDocument",{source:`window.__apiLiteCalls = [];
window.fetch = async function(input, init) {
  const request = new Request(input,init);
  const body = request.method === "POST" ? await request.clone().text() : null;
  window.__apiLiteCalls.push({url:request.url,method:request.method,postData:body,headers:Object.fromEntries(request.headers),credentials:request.credentials,redirect:request.redirect});
  const fixture = window.__apiLiteFixture;
  if (!fixture) throw new Error("No fixture configured");
  return new Response(JSON.stringify(fixture.data),{status:fixture.status,headers:{"Content-Type":"application/json"}});
};`});
  }
  await page.goto(pathToFileURL(config.file).href);
  await pump();
  const first = await view();
  check("noBusinessRequestOnOpen",requests().length === 0 && report.receipts.length === 0
    && (config.mode !== "Mock" || (await page.evaluate(()=>window.__apiLiteCalls.length)) === 0));
  check("noExternalPageResources",first.externalNodes === 0);
  check("viewportFits",first.width === config.width && first.scrollWidth <= first.width + 1);
  check("connectPolicyScoped",first.policy.includes("default-src 'none'") && first.policy.includes("connect-src") && first.policy.includes(new URL(config.url).origin));
  if (config.mode === "Mock") {
    for (const item of config.samples) {
      const state = await fetchState(item,state =>
        item.cells ? matchesRows(state,[item.cells]) : new RegExp(item.text).test(state.text));
      check(item.name, item.cells ? matchesRows(state,[item.cells]) : !state.cells.flat().includes("00127") && new RegExp(item.text).test(state.text));
      if (item.chart) check(item.name+"Chart",state.graphics.some(graph=>graph.includes(item.chart)));
      const call = mockObserved.at(-1);
      check(item.name+"Request",mockObserved.length === config.samples.indexOf(item)+1 && exactRequest(call)
        && call.credentials === "omit" && call.redirect === "error");
      report.receipts.push({action:"fulfilled",method:call.method,status:item.status});
      if (item.xss) check("responseValueIsLiteralText",!state.dataMarkup && state.text.includes(item.xss));
      check(item.name+"Viewport", state.scrollWidth <= state.width + 1);
      if (item.screenshot) await page.screenshot({path:item.screenshot});
    }
    check("allMockRequestsMatchContract",requests().length === 0 && report.receipts.length === config.samples.length && report.receipts.every(r=>r.action==="fulfilled"));
  } else {
    const state = await fetchState({},state=>state.cells.some(row=>row.length >= config.minimumCells));
    await pump();
    const direct = requests().filter(r=>r.params.request.method===config.method);
    check("oneExactRealRequest",direct.length===1 && exactRequest(direct[0].params.request) && report.receipts.every(r=>r.action==="released"));
    const net = direct[0].params;
    check("noCredentialHeaders",!credentialHeaders(net.request.headers) && !events.some(e=>e.method==="Network.requestWillBeSentExtraInfo" && e.params.requestId===net.requestId && credentialHeaders(e.params.headers)));
    const result = received().find(r=>r.params.requestId===net.requestId)?.params.response;
    report.httpStatus = result?.status ?? null;
    check("realHttp200",report.httpStatus===200);
    const response = await page.cdp("Network.getResponseBody",{requestId:net.requestId});
    const bytes = Buffer.from(response.body,response.base64Encoded?"base64":"utf8");
    report.responseSha256 = sha(bytes);
    const json = JSON.parse(bytes.toString("utf8"));
    const rows = config.method==="POST" ? json.resultList.map(row=>config.fields.map(field=>row[field])) :
      json.features.map(feature=>[feature.properties.place, feature.properties.mag, feature.geometry.coordinates[2]]);
    report.dataRows = rows.length;
    check("pageMatchesRealRows",rows.length>0 && rows.length<=config.rowLimit && matchesRows(state,rows));
    if (config.oracle) check("matchesIndependentRecord",equal(rows,config.oracle));
    if (config.method==="GET") {
      const timestamps = json.features.map(feature=>feature.properties.time);
      const normalizeUtc = s=>Date.parse(String(s).replace(/( UTC|（UTC）)$/i,"").replace(" ","T").replace(/(?<=\d)$/,"Z"));
      check("geoJsonUtcTimes",equal(state.dateTimes.map(s=>Date.parse(s)),timestamps) ||
        equal(state.utcTexts.map(normalizeUtc),timestamps));
    }
    check("realChartVisible",state.graphics.length > 0);
    check("realViewportFits",state.scrollWidth <= state.width + 1);
  }
  report.runtimeIssues = await page.evaluate(()=>window.__runtimeIssues);
  check("noRuntimeErrors",report.runtimeIssues.length===0);
  if (config.mode==="Real") await page.screenshot({path:config.screenshot});
  report.result = "PASS";
} catch (error) {
  report.failedCheck = error.message;
  report.observations = {requests:requests().length, responses:received().length};
  report.runtimeIssues = await page.evaluate(()=>window.__runtimeIssues).catch(()=>null);
  report.failedView = await view().catch(()=>null);
  if (config.failureScreenshot) await page.screenshot({path:config.failureScreenshot}).catch(()=>null);
} finally {
  await task.finish({keep:[]});
  await fs.writeFile(config.report,JSON.stringify(report,null,2)+"\n",{mode:0o600});
  console.log(JSON.stringify({...report,failedView:undefined}));
}
