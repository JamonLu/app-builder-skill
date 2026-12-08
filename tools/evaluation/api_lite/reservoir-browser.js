const fixture = FIXTURE;
const fs = await import("node:fs/promises");
const {createHash} = await import("node:crypto");
const {pathToFileURL} = await import("node:url");
const sha = value=>createHash("sha256").update(value).digest("hex");
const normalized = x => Array.isArray(x) ? x.map(normalized) : x && typeof x === "object" ?
  Object.fromEntries(Object.keys(x).sort().map(k=>[k,normalized(x[k])])) : x;
const compare = (a,b)=>JSON.stringify(normalized(a))===JSON.stringify(normalized(b));
const task = await taskSpace("水库工程画像真实接口验收");
const page = task.page("p1");
const report={result:"FAIL",checks:{},responseSummary:[],rejectedRequests:0,actualCalls:[],artifactSha256:sha(await fs.readFile(fixture.path))};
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
    const spec=known.get(request.url), identifier=request.method+" "+request.url;
    let payload;
    try {payload=JSON.parse(request.postData||"null");} catch {}
    const admitted=allow && spec && !seen.has(identifier) && !headerHasCredential(request.headers) &&
      (request.method==="OPTIONS" || request.method===spec.method && compare(payload,spec.body));
    if (admitted) {
      seen.add(identifier);
      await page.cdp("Fetch.continueRequest",{requestId});
      report.actualCalls.push({operationId:spec.id,method:request.method});
    } else {
      report.rejectedRequests++;
      await page.cdp("Fetch.failRequest",{requestId,errorReason:"BlockedByClient"});
    }
  }
};
const capture = () => page.evaluate(()=>{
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
const requests=()=>observations.filter(e=>e.method==="Network.requestWillBeSent"&&pna(e.params?.request?.url));
const outputs=[];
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
  for (const c of fixture.cases) {
    const match=actualPosts.filter(e=>e.params.request.url===c.url);
    if (match.length!==1) throw Error(c.id+" 请求次数不符");
    const {request,requestId}=match[0].params;
    if (!compare(JSON.parse(request.postData),c.body)||headerHasCredential(request.headers)) throw Error(c.id+" 实际请求越界");
    const event=observations.find(e=>e.method==="Network.responseReceived"&&e.params.requestId===requestId);
    const status=event?.params.response.status || null;
    const summary={operationId:c.id,purpose:c.purpose,status,records:0,projectionMatches:false};
    report.responseSummary.push(summary);
    if (status!==200) continue;
    const response=await page.cdp("Network.getResponseBody",{requestId});
    const bytes=Buffer.from(response.body,response.base64Encoded?"base64":"utf8");
    const data=JSON.parse(bytes);
    const rows=data.resultList;
    if (!Array.isArray(rows)||rows.length>c.rowLimit||
        rows.some(row=>!row||Object.keys(row).some(key=>!c.projection.includes(key)))) throw Error(c.id+" 响应超出投影或行数约束");
    summary.records=rows.length;
    summary.projectionMatches=true;
    summary.responseSha256=sha(bytes);
    outputs.push({operationId:c.id,purpose:c.purpose,rows});
  }
  report.chartCount=view.displayedChartCount;
  report.mapCanvases=view.mapCanvases;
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
    /日雨量|日降雨|日累计|降雨日统计/.test(el.innerText)&&el.getClientRects().length)?.innerText.trim());
  if (fixture.dailyButton || dailyControl) {
    await page.click(fixture.dailyButton || 'loc=role:button[name="'+dailyControl+'"]');
    daily=await capture();
    await page.screenshot({path:fixture.delivery+"/daily.png"});
  }
  await pump();
  report.dailyChartObserved=(daily||view).chartOptions.some(chart=>
    /雨/.test(chart.label||"") || chart.series.some(series=>/雨/.test(series.name||"")));
  requireCheck("localInteractionsNoAdditionalCalls",report.rejectedRequests===0);
  await page.evaluate(()=>window.scrollTo(0,0));
  await page.cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:false});
  const mobile=await capture();
  requireCheck("mobileFits",mobile.width===390&&mobile.scrollWidth<=391);
  report.mobileRuntimeIssues=mobile.runtimeIssues;
  await page.screenshot({path:fixture.delivery+"/mobile.png"});
  report.result="PASS";
  await fs.writeFile(fixture.boundData,JSON.stringify({live:outputs,view,daily,mobile: {width:mobile.width,scrollWidth:mobile.scrollWidth}},null,2)+"\n",{mode:0o600});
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
