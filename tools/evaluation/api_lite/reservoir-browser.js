const fixture = FIXTURE;
const fs = await import("node:fs/promises");
const {createHash} = await import("node:crypto");
const {pathToFileURL} = await import("node:url");
const sha = value=>createHash("sha256").update(value).digest("hex");
const normalized = x => Array.isArray(x) ? x.map(normalized) : x && typeof x === "object" ?
  Object.fromEntries(Object.keys(x).sort().map(k=>[k,normalized(x[k])])) : x;
const compare = (a,b)=>JSON.stringify(normalized(a))===JSON.stringify(normalized(b));
const withoutPage = x => {
  if (!x || typeof x !== "object" || Array.isArray(x)) return x;
  const copy = {...x};
  delete copy.pageNo;
  return copy;
};
const maxPageNo = Number.isInteger(fixture.maxPageNo) && fixture.maxPageNo > 0 ? fixture.maxPageNo : null;
const task = await taskSpace("水库工程画像真实接口验收");
const page = task.page("p1");
const report={
  result:"FAIL",
  checks:{},
  responseSummary:[],
  rejectedRequests:0,
  actualCalls:[],
  pagination:{hasPaginationControls:false,realButtonFound:false,realClickedOperationId:null,realPage2Status:null,realPage2Records:null,realPageUpdated:false,realNote:null},
  mockPaginationAndDate:{result:"NOT_RUN",checks:{},details:{}},
  artifactSha256:sha(await fs.readFile(fixture.path))
};
const requireCheck = (name,passed) => {report.checks[name]=!!passed;if(!passed)throw Error(name);};
const observations=[], known=new Map(fixture.cases.map(row=>[row.url,row]));
const seen=new Set();
const headerHasCredential = headers => Object.keys(headers||{}).some(k=>/^(authorization|cookie|proxy-authorization|x-api-key)$/i.test(k));
let allow=false;
const pump = async () => {
  const batch=await page.events();
  for (const event of Array.isArray(batch)?batch:batch.events||[]) {
    observations.push(event);
    if (event.method!=="Fetch.requestPaused") continue;
    const {request,requestId}=event.params;
    const spec=known.get(request.url);
    if (request.method==="OPTIONS" && allow && spec && !headerHasCredential(request.headers)) {
      await page.cdp("Fetch.continueRequest",{requestId});
      report.actualCalls.push({operationId:spec.id,method:"OPTIONS"});
      continue;
    }
    let payload;
    try {payload=JSON.parse(request.postData||"null");} catch {}
    const validPage = payload && typeof payload==="object" && Number.isInteger(payload.pageNo) &&
      payload.pageNo>=1 && (maxPageNo===null || payload.pageNo<=maxPageNo) && compare(withoutPage(payload),withoutPage(spec?.body));
    const identifier = validPage ? `${request.method} ${request.url} #${payload.pageNo}` : null;
    const admitted=allow && spec && !headerHasCredential(request.headers) &&
      request.method===spec.method && validPage && !seen.has(identifier);
    if (admitted) {
      seen.add(identifier);
      await page.cdp("Fetch.continueRequest",{requestId});
      report.actualCalls.push({operationId:spec.id,method:request.method,pageNo:payload.pageNo});
    } else {
      report.rejectedRequests++;
      await page.cdp("Fetch.failRequest",{requestId,errorReason:"BlockedByClient"});
    }
  }
};
const capture = (targetPage = page) => targetPage.evaluate(()=>{
  const visible = [...document.querySelectorAll("section,article")].filter(e=>e.getClientRects().length)
    .map(e=>({key:e.id,heading:e.querySelector('h2,h3')?.innerText||"",text:e.innerText.slice(0,4500)}));
  const htmlMetrics = Object.fromEntries(["overview-facts","levels-block","water-block","rain-block","map-facts"].map(id=>[id,
    Object.fromEntries([...document.querySelectorAll("#"+id+" dt")].filter(e=>e.nextElementSibling?.matches("dd"))
     .map(e=>[e.innerText.trim(),e.nextElementSibling.innerText.trim()]))]));
  const chartOptions = [...document.querySelectorAll("[_echarts_instance_]")].map(root=>{
    const group = root.closest("section,article");
    const options = window.echarts?.getInstanceByDom(root)?.getOption();
    return {label:root.getAttribute("aria-label"), region:group?.querySelector("h2,h3")?.innerText||"",
      axesX:options?.xAxis?.map(axis=>({type:axis.type,data:axis.data,name:axis.name}))||[],
      series:(options?.series||[]).map(series=>({type:series.type,data:series.data,name:series.name}))};
  });
  return {title:document.title,text:document.body.innerText,sections:visible,htmlMetrics,chartOptions,
    outbound:window.__readback.requests,csp:window.__readback.csp,
    runtimeIssues:window.__readback.errors,
    scriptOrStylesheetExternal:!!document.querySelector("script[src],link[rel=stylesheet][href],iframe,object,embed"),
    displayedChartCount:[...document.querySelectorAll("[_echarts_instance_]")].filter(e=>e.clientWidth && e.clientHeight).length,
    mapCanvases:document.querySelectorAll(".maplibregl-canvas").length,width:innerWidth,scrollWidth:document.documentElement.scrollWidth};
});
const pna = (url)=>/^https?:/.test(url||"");
const requests=(obs = observations)=>obs.filter(e=>e.method==="Network.requestWillBeSent"&&pna(e.params?.request?.url));
const isDateLikeKey = k => !/_name$/i.test(k) && (/(dt|date|time|tm)$/i.test(k) || /(date|time)/i.test(k));
const collectRawTimestamps = (rows, opId) => {
  const raw = [];
  for (const row of rows || []) {
    if (!row || typeof row !== "object") continue;
    for (const [k, v] of Object.entries(row)) {
      if (isDateLikeKey(k) && typeof v === "number" && Number.isSafeInteger(v) && Math.abs(v) >= 1e10) {
        raw.push({operationId: opId, field: k, raw: String(v)});
      }
    }
  }
  return raw;
};
const outputs=[];
const rawTimestampValues=[];
try {
  requireCheck("sameArtifact",report.artifactSha256===fixture.artifactSha256);
  await page.goto("about:blank");
  await page.cdp("Emulation.setDeviceMetricsOverride",{width:1440,height:1040,deviceScaleFactor:1,mobile:false});
  await page.cdp("Network.enable");
  await page.cdp("Network.setCacheDisabled",{cacheDisabled:true});
  await page.cdp("Fetch.enable",{patterns:[{urlPattern:"http://*",requestStage:"Request"},{urlPattern:"https://*",requestStage:"Request"}]});
  await page.cdp("Page.addScriptToEvaluateOnNewDocument",{source:`window.__readback={requests:[],csp:[],errors:[]};
const runFetch=window.fetch.bind(window);
window.fetch=(input,init)=>{const req=new Request(input,init);window.__readback.requests.push({url:req.url,method:req.method,credentials:req.credentials,redirect:req.redirect});return runFetch(req)};
addEventListener('securitypolicyviolation',e=>window.__readback.csp.push(e.violatedDirective));
addEventListener('error',e=>window.__readback.errors.push(e.message||'resource error'));
addEventListener('unhandledrejection',e=>window.__readback.errors.push(String(e.reason)));`});
  await page.goto(pathToFileURL(fixture.path).href);
  await pump();
  const first=await capture();
  requireCheck("selfContained",!first.scriptOrStylesheetExternal);
  requireCheck("noAutomaticNetwork",requests().length===0&&first.outbound.length===0);
  requireCheck("chosenReservoirVisible",first.text.includes(fixture.identity.res_name));
  requireCheck("desktopFits",first.width===1440&&first.scrollWidth<=1441);
  const control = await page.evaluate(()=>{
    const buttons=[...document.querySelectorAll("button")];
    return buttons.filter(x=>!x.disabled && x.getClientRects().length && /加载|查询|刷新|读取/.test(x.innerText))
      .map(x=>({text:x.innerText.trim(),id:x.id})).filter(x=>x.text.length<30);
  });
  if (!control.length) throw Error("未找到实际查询控件");
  report.trigger=control[0].text;
  allow=true;
  await page.click(fixture.queryButton || (control[0].id ? "#"+control[0].id : 'loc=role:button[name="'+control[0].text+'"]'));
  const expiry=Date.now()+22000;
  let complete=false;
  while (Date.now()<expiry) {
    await pump();
    const ids=observations.filter(e=>e.method==="Network.loadingFinished"||e.method==="Network.loadingFailed").map(e=>e.params?.requestId);
    const posts=requests().filter(e=>e.params.request.method==="POST");
    if (posts.length>=fixture.cases.length && posts.every(p=>ids.includes(p.params.requestId))) {
      complete=true;
      break;
    }
    await new Promise(resolve=>setTimeout(resolve,100));
  }
  await pump();
  allow=false;
  requireCheck("allExpectedCallsSettled",complete);
  const view=await capture();
  requireCheck("noUnexpectedRequests",report.rejectedRequests===0 && view.outbound.length===fixture.cases.length);
  requireCheck("credentialAndRedirectPolicy",view.outbound.every(r=>r.credentials==="omit"&&r.redirect==="error"));
  requireCheck("cspClean",view.csp.length===0);
  requireCheck("noRuntimeErrors",view.runtimeIssues.length===0);
  requireCheck("chartRendered",view.displayedChartCount>0);
  const actualPosts=requests().filter(e=>e.params.request.method==="POST");
  let expectMorePages = false;
  for (const c of fixture.cases) {
    const match=actualPosts.filter(e=>e.params.request.url===c.url);
    if (match.length!==1) throw Error(c.id+" 请求次数不符");
    const {request,requestId}=match[0].params;
    if (!compare(JSON.parse(request.postData),c.body)||headerHasCredential(request.headers)) throw Error(c.id+" 实际请求越界");
    const event=observations.find(e=>e.method==="Network.responseReceived"&&e.params.requestId===requestId);
    const status=event?.params.response.status || null;
    const summary={operationId:c.id,purpose:c.purpose,status,records:0,totalCount:null,projectionMatches:false};
    report.responseSummary.push(summary);
    if (status!==200) continue;
    const response=await page.cdp("Network.getResponseBody",{requestId});
    const bytes=Buffer.from(response.body,response.base64Encoded?"base64":"utf8");
    const data=JSON.parse(bytes);
    const rows=data.resultList;
    if (!Array.isArray(rows)||rows.length>c.rowLimit||
        rows.some(row=>!row||Object.keys(row).some(key=>!c.projection.includes(key)))) throw Error(c.id+" 响应超出投影或行数约束");
    summary.records=rows.length;
    if (typeof data.totalCount === "number") summary.totalCount = data.totalCount;
    if (c.rowLimit > 1 && ((typeof data.totalCount === "number" && data.totalCount > rows.length) || rows.length >= c.rowLimit)) {
      expectMorePages = true;
    }
    rawTimestampValues.push(...collectRawTimestamps(rows, c.id));
    summary.projectionMatches=true;
    summary.responseSha256=sha(bytes);
    outputs.push({operationId:c.id,purpose:c.purpose,rows});
  }
  const leakedTimestamps = rawTimestampValues.filter(item => view.text.includes(item.raw));
  report.leakedTimestamps = leakedTimestamps;
  requireCheck("noRawTimestampLeak", leakedTimestamps.length === 0);

  report.chartCount=view.displayedChartCount;
  report.mapCanvases=view.mapCanvases;
  report.desktopAfterLoadMetrics={width:view.width,scrollWidth:view.scrollWidth};
  requireCheck("identityAndAtLeastTwoBusinessSections",
      outputs.filter(set=>set.rows.length).length>=3 && outputs.some(set=>set.rows.some(r=>r.guid===fixture.identity.guid&&r.res_name===fixture.identity.res_name)));
  report.unavailableServices=report.responseSummary.filter(item=>item.status!==200||item.records===0).map(item=>item.operationId);

  await page.screenshot({path:fixture.delivery+"/desktop.png"});
  const {cssContentSize:size}=await page.cdp("Page.getLayoutMetrics");
  if (size.height>1040 && size.height<6500) {
    const full=await page.cdp("Page.captureScreenshot",{format:"png", captureBeyondViewport:true,
      clip:{x:0,y:0,width:1440,height:size.height,scale:1}});
    await fs.writeFile(fixture.delivery+"/desktop-full.png",Buffer.from(full.data,"base64"),{mode:0o600});
  }
  let daily;
  const dailyControl=await page.evaluate(()=>[...document.querySelectorAll("button,[role=tab]")].find(el=>
    /日总降雨量|日雨量|日降雨|日累计|降雨日统计/.test(el.innerText)&&el.getClientRects().length)?.innerText.trim());
  if (fixture.dailyButton || dailyControl) {
    await page.click(fixture.dailyButton || 'loc=role:button[name="'+dailyControl+'"]');
    daily=await capture();
    await page.screenshot({path:fixture.delivery+"/daily.png"});
  } else {
    const switchedSelect=await page.evaluate(()=>{
      const sel=[...document.querySelectorAll("select")].find(s=>
        s.getClientRects().length && !s.disabled &&
        [...s.options].some(o=>/日总降雨量|日雨量|日降雨|日累计|降雨日统计/.test(o.textContent||"")));
      if (!sel) return false;
      const opt=[...sel.options].find(o=>/日总降雨量|日雨量|日降雨|日累计|降雨日统计/.test(o.textContent||""));
      if (!opt) return false;
      sel.value=opt.value;
      sel.dispatchEvent(new Event("change",{bubbles:true}));
      return true;
    });
    if (switchedSelect) {
      await new Promise(resolve=>setTimeout(resolve,150));
      daily=await capture();
      await page.screenshot({path:fixture.delivery+"/daily.png"});
    }
  }
  await pump();
  report.dailyChartObserved=(daily||view).chartOptions.some(chart=>
    /雨/.test(chart.label||"") || chart.series.some(series=>/雨/.test(series.name||"")));
  requireCheck("localInteractionsNoAdditionalCalls",report.rejectedRequests===0);

  // Check pagination controls & Real page 2 interaction if available
  const pagerButtons = await page.evaluate(() => {
    const els = [...document.querySelectorAll("button,[role=button]")].filter(el => el.getClientRects().length);
    return els.map((el, idx) => ({
      idx,
      text: (el.innerText || "").trim(),
      aria: (el.getAttribute("aria-label") || "").trim(),
      disabled: !!el.disabled || el.getAttribute("aria-disabled") === "true",
      sectionText: (el.closest("section,article")?.querySelector("h2,h3")?.innerText || "").trim()
    })).filter(b => /下一页|下页|Next|›|»/i.test(b.text) || /下一页|下页|Next/i.test(b.aria));
  });
  report.pagination.hasPaginationControls = pagerButtons.length > 0;
  requireCheck("paginationControlsRendered", pagerButtons.length > 0);
  const enabledNext = pagerButtons.find(b => !b.disabled);
  if (enabledNext) {
    report.pagination.realButtonFound = true;
    const beforePostCount = requests().filter(e => e.params.request.method === "POST").length;
    const beforeSnapshot = (daily || view).text;
    allow = true;
    await page.evaluate(() => {
      const els = [...document.querySelectorAll("button,[role=button]")].filter(el => el.getClientRects().length);
      const match = els.find(el => {
        const t = (el.innerText || "").trim();
        const a = (el.getAttribute("aria-label") || "").trim();
        return !el.disabled && el.getAttribute("aria-disabled") !== "true" &&
          (/下一页|下页|Next|›|»/i.test(t) || /下一页|下页|Next/i.test(a));
      });
      if (match) match.click();
    });
    const p2Expiry = Date.now() + 12000;
    let p2Post = null;
    while (Date.now() < p2Expiry) {
      await pump();
      const allPosts = requests().filter(e => e.params.request.method === "POST");
      if (allPosts.length > beforePostCount) {
        const candidate = allPosts[allPosts.length - 1];
        const doneIds = observations.filter(e => e.method === "Network.loadingFinished" || e.method === "Network.loadingFailed").map(e => e.params?.requestId);
        if (doneIds.includes(candidate.params.requestId)) {
          p2Post = candidate;
          break;
        }
      }
      await new Promise(resolve => setTimeout(resolve, 100));
    }
    await pump();
    allow = false;
    if (!p2Post) throw Error("点击下一页未发出服务端分页请求");
    const p2Payload = JSON.parse(p2Post.params.request.postData || "null");
    const p2Spec = known.get(p2Post.params.request.url);
    report.pagination.realClickedOperationId = p2Spec?.id || null;
    if (!p2Payload || p2Payload.pageNo !== 2) throw Error("下一页请求未传 pageNo=2");
    const p2RespEvent = observations.find(e => e.method === "Network.responseReceived" && e.params.requestId === p2Post.params.requestId);
    const p2Status = p2RespEvent?.params.response.status || null;
    report.pagination.realPage2Status = p2Status;
    if (p2Status !== 200) throw Error("第2页真实请求未返回200");
    const p2Body = await page.cdp("Network.getResponseBody", {requestId: p2Post.params.requestId});
    const p2Json = JSON.parse(Buffer.from(p2Body.body, p2Body.base64Encoded ? "base64" : "utf8"));
    const p2Rows = p2Json.resultList;
    if (!Array.isArray(p2Rows) || p2Rows.length > p2Spec.rowLimit ||
        p2Rows.some(row => !row || Object.keys(row).some(key => !p2Spec.projection.includes(key)))) {
      throw Error("第2页响应超出投影或行数约束");
    }
    report.pagination.realPage2Records = p2Rows.length;
    await new Promise(resolve => setTimeout(resolve, 150));
    const afterP2 = await capture();
    await page.screenshot({path:fixture.delivery+"/page2.png"});
    report.pagination.realPageUpdated = afterP2.text !== beforeSnapshot && afterP2.runtimeIssues.length === 0 && report.rejectedRequests === 0;
    requireCheck("realPaginationPage2", report.pagination.realPageUpdated && report.rejectedRequests === 0);
  } else {
    report.pagination.realNote = expectMorePages
      ? "expected_multi_page_but_no_enabled_next_button"
      : "all_real_lists_within_single_page";
    requireCheck("realPaginationHandled", !expectMorePages);
  }

  await page.evaluate(()=>window.scrollTo(0,0));
  await page.cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:false});
  const mobile=await capture();
  report.mobileMetrics={width:mobile.width,scrollWidth:mobile.scrollWidth};
  report.checks.mobileFits=(mobile.width===390&&mobile.scrollWidth<=391);
  if (!report.checks.mobileFits) {
    report.mobileOverflowElements=await page.evaluate(()=>{
      const vw=window.innerWidth;
      return [...document.querySelectorAll("*")].map(el=>{
        const r=el.getBoundingClientRect();
        return {tag:el.tagName.toLowerCase(),id:el.id||"",cls:String(el.className||"").slice(0,60),left:Math.round(r.left),right:Math.round(r.right),width:Math.round(r.width)};
      }).filter(x=>x.width>0&&x.right>vw+1).slice(0,8);
    });
  }
  report.mobileRuntimeIssues=mobile.runtimeIssues;
  await page.screenshot({path:fixture.delivery+"/mobile.png"});

  // Deterministic Mock sub-check on a fresh isolated page p2 for negative ms, zero, empty, and server pagination 1->2
  const page2 = await task.newPage();
  const mockObs = [];
  const mockPosts = [];
  const makeMockRow = (spec, rowIdx, pageNo) => {
    const row = {};
    const guidVal = fixture.identity.guid;
    for (const col of spec.projection) {
      if (["guid","res_guid","project_guid","water_project_guid"].includes(col)) row[col] = guidVal;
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
      } else if (col === "day_total_rainfall") row[col] = pageNo === 2 ? 88.5 + rowIdx : (rowIdx === 0 ? 0 : 12.3);
      else if (col === "day_avg_level" || col === "res_level" || col === "stag") row[col] = pageNo === 2 ? 99.1 + rowIdx * 0.1 : 56.2 + rowIdx * 0.1;
      else if (col === "cap" || col === "area" || col === "sur_area" || col === "tot_cap" || col === "norm_pool_cap" || col === "dead_cap") row[col] = 10.5 + rowIdx;
      else if (/(stag|level|dayrz|yestrz|std_tp)/i.test(col)) row[col] = 55.0 + rowIdx * 0.2;
      else if (/(long)/i.test(col)) row[col] = 116.52269;
      else if (/(lat)/i.test(col)) row[col] = 28.09713;
      else if (/(month|day|order_id|eng_scal|is_complete|is_normal|is_identify)/i.test(col)) row[col] = pageNo === 2 ? 2 : 1;
      else if (col === "patrol_type_name") row[col] = pageNo === 2 ? `MOCK_PAGE2_巡查_${rowIdx + 1}` : `首屏日常巡查_${rowIdx + 1}`;
      else if (col === "user_unit" || col === "c_unit_name" || col === "m_unit_name") row[col] = pageNo === 2 ? `MOCK_PAGE2_单位_${rowIdx + 1}` : `首屏管理单位_${rowIdx + 1}`;
      else if (col === "define_desc" || col === "range_line_type") row[col] = pageNo === 2 ? `MOCK_PAGE2_范围_${rowIdx + 1}` : `管理范围_${rowIdx + 1}`;
      else row[col] = pageNo === 2 ? `MOCK_P2_${col}_${rowIdx + 1}` : `MOCK_P1_${col}_${rowIdx + 1}`;
    }
    return row;
  };
  const emptyId = "hydro_1895007850568425473";
  const pumpMock = async () => {
    const batch = await page2.events();
    for (const event of Array.isArray(batch) ? batch : batch.events || []) {
      mockObs.push(event);
      if (event.method !== "Fetch.requestPaused") continue;
      const {request, requestId} = event.params;
      const spec = known.get(request.url);
      if (request.method === "OPTIONS" && spec) {
        await page2.cdp("Fetch.fulfillRequest", {
          requestId,
          responseCode: 204,
          responseHeaders: [
            {name: "Access-Control-Allow-Origin", value: "*"},
            {name: "Access-Control-Allow-Methods", value: "POST, OPTIONS"},
            {name: "Access-Control-Allow-Headers", value: "Content-Type"}
          ],
          body: ""
        });
        continue;
      }
      if (!spec || request.method !== "POST") {
        await page2.cdp("Fetch.failRequest", {requestId, errorReason: "BlockedByClient"});
        continue;
      }
      let payload;
      try {payload = JSON.parse(request.postData || "null");} catch {}
      const pageNo = Number.isInteger(payload?.pageNo) ? payload.pageNo : 1;
      mockPosts.push({id: spec.id, url: request.url, pageNo});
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
        resultList = Array.from({length: count}, (_, i) => makeMockRow(spec, i, pageNo));
        totalCount = spec.rowLimit + 4;
      } else {
        resultList = [makeMockRow(spec, 0, pageNo)];
        totalCount = 1;
      }
      const bodyJson = JSON.stringify({code: 200, success: true, totalCount, resultList});
      await page2.cdp("Fetch.fulfillRequest", {
        requestId,
        responseCode: 200,
        responseHeaders: [
          {name: "Access-Control-Allow-Origin", value: "*"},
          {name: "Content-Type", value: "application/json"}
        ],
        body: Buffer.from(bodyJson, "utf8").toString("base64")
      });
    }
  };
  await page2.goto("about:blank");
  await page2.cdp("Emulation.setDeviceMetricsOverride",{width:1440,height:1040,deviceScaleFactor:1,mobile:false});
  await page2.cdp("Network.enable");
  await page2.cdp("Fetch.enable",{patterns:[{urlPattern:"http://*",requestStage:"Request"},{urlPattern:"https://*",requestStage:"Request"}]});
  await page2.cdp("Page.addScriptToEvaluateOnNewDocument",{source:`window.__readback={requests:[],csp:[],errors:[]};
const runFetch=window.fetch.bind(window);
window.fetch=(input,init)=>{const req=new Request(input,init);window.__readback.requests.push({url:req.url,method:req.method,credentials:req.credentials,redirect:req.redirect});return runFetch(req)};
addEventListener('securitypolicyviolation',e=>window.__readback.csp.push(e.violatedDirective));
addEventListener('error',e=>window.__readback.errors.push(e.message||'resource error'));
addEventListener('unhandledrejection',e=>window.__readback.errors.push(String(e.reason)));`});
  await page2.goto(pathToFileURL(fixture.path).href);
  await pumpMock();
  await page2.click(fixture.queryButton || (control[0].id ? "#"+control[0].id : 'loc=role:button[name="'+control[0].text+'"]'));
  const mExpiry = Date.now() + 15000;
  while (Date.now() < mExpiry) {
    await pumpMock();
    const ids = mockObs.filter(e => e.method === "Network.loadingFinished" || e.method === "Network.loadingFailed").map(e => e.params?.requestId);
    const posts = requests(mockObs).filter(e => e.params.request.method === "POST");
    if (posts.length >= fixture.cases.length && posts.every(p => ids.includes(p.params.requestId))) break;
    await new Promise(resolve => setTimeout(resolve, 100));
  }
  await pumpMock();
  const mockView1 = await capture(page2);
  const mockNoNegativeRawLeak = !mockView1.text.includes("-220898880000") && !mockView1.text.includes("1765065600000");
  const mockZeroRetained = /\b0(\.0+)?\b/.test(mockView1.text);
  const mockNextBtn = await page2.evaluate(() => {
    const els = [...document.querySelectorAll("button,[role=button]")].filter(el => el.getClientRects().length);
    const match = els.find(el => !el.disabled && el.getAttribute("aria-disabled") !== "true" &&
      (/下一页|下页|Next|›|»/i.test((el.innerText || "").trim()) || /下一页|下页|Next/i.test((el.getAttribute("aria-label") || "").trim())));
    if (!match) return null;
    return {
      text: (match.innerText || "").trim(),
      sectionText: (match.closest("section,article")?.querySelector("h2,h3")?.innerText || "").trim()
    };
  });
  let mockPage2Requested = false;
  let mockPage2Rendered = false;
  if (mockNextBtn) {
    const beforeMockCount = mockPosts.length;
    await page2.evaluate(() => {
      const els = [...document.querySelectorAll("button,[role=button]")].filter(el => el.getClientRects().length);
      const match = els.find(el => !el.disabled && el.getAttribute("aria-disabled") !== "true" &&
        (/下一页|下页|Next|›|»/i.test((el.innerText || "").trim()) || /下一页|下页|Next/i.test((el.getAttribute("aria-label") || "").trim())));
      if (match) match.click();
    });
    const p2MockExp = Date.now() + 8000;
    while (Date.now() < p2MockExp) {
      await pumpMock();
      if (mockPosts.length > beforeMockCount) {
        const latest = mockPosts[mockPosts.length - 1];
        if (latest.pageNo === 2) {
          mockPage2Requested = true;
          await new Promise(resolve => setTimeout(resolve, 200));
          await pumpMock();
          break;
        }
      }
      await new Promise(resolve => setTimeout(resolve, 100));
    }
    const mockView2 = await capture(page2);
    mockPage2Rendered = mockPage2Requested && mockView2.text !== mockView1.text &&
      (/MOCK_PAGE2_|MOCK_P2_|88\.5|99\.1|2025-11-25|第\s*2\s*页|2\s*\/\s*2/.test(mockView2.text)) &&
      mockView2.runtimeIssues.length === 0;
    report.mockPaginationAndDate.details = {
      clickedSection: mockNextBtn.sectionText,
      clickedText: mockNextBtn.text,
      mockPage2Posts: mockPosts.filter(p => p.pageNo === 2)
    };
  }
  report.mockPaginationAndDate.checks = {
    mockNoNegativeRawLeak,
    mockZeroRetained,
    mockNextButtonEnabled: !!mockNextBtn,
    mockPage2Requested,
    mockPage2Rendered,
    mockRuntimeClean: mockView1.runtimeIssues.length === 0 && mockView1.csp.length === 0
  };
  report.mockPaginationAndDate.result = Object.values(report.mockPaginationAndDate.checks).every(Boolean) ? "PASS" : "FAIL";
  report.checks.mockBoundaryAndPagination = report.mockPaginationAndDate.result === "PASS";
  const failedChecks = Object.entries(report.checks).filter(([, ok]) => !ok).map(([k]) => k);
  report.result = failedChecks.length === 0 ? "PASS" : "FAIL";
  if (failedChecks.length) report.failure = failedChecks.join(", ");
  await fs.writeFile(fixture.boundData,JSON.stringify({live:outputs,view,daily,mobile:{width:mobile.width,scrollWidth:mobile.scrollWidth}},null,2)+"\n",{mode:0o600});
} catch(error) {
  report.failure=String(error);
  report.attempted = requests().length;
  const state=await capture().catch(()=>null);
  await page.screenshot({path:fixture.delivery+"/failure.png"}).catch(()=>{});
  if (state) await fs.writeFile(fixture.boundData,JSON.stringify({live:outputs,view:state},null,2)+"\n",{mode:0o600});
} finally {
  await fs.writeFile(fixture.output,JSON.stringify(report,null,2)+"\n",{mode:0o600});
  console.log(JSON.stringify(report));
  await task.finish({keep:[]});
}
