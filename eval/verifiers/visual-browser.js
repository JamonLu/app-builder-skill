const input = INPUT;
const fs = await import("node:fs/promises");
const {createHash} = await import("node:crypto");
const {pathToFileURL} = await import("node:url");
const sha = b => createHash("sha256").update(b).digest("hex");
const task = await taskSpace(input.label);
const page = task.page("p1");
const report = {artifactSha256:sha(await fs.readFile(input.file)), checks:{}, result:"FAIL"};
const logs = [];
const check = (name, value) => { report.checks[name] = !!value; if (!value) throw Error(name); };
const readEvents = async () => {
  const batch = await page.events();
  logs.push(...(Array.isArray(batch)?batch:batch.events||[]));
};
const changeNetwork = offline => page.cdp("Network.emulateNetworkConditions", {
  offline, latency:0, downloadThroughput:offline?0:-1,uploadThroughput:offline?0:-1
});
const networkRequests = () => logs.filter(e=>e.method==="Network.requestWillBeSent" && /^https?:/.test(e.params?.request?.url||""));
const device = (width,height) => page.cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false});
function instrument() {
  const data = {workers:[], maps:[], contexts:[], csp:[], errors:[]};
  window.__appBuilderWitness = data;
  const NativeWorker = window.Worker;
  window.Worker = new Proxy(NativeWorker, {construct(ctor,args) {
    const instance = Reflect.construct(ctor,args);
    data.workers.push(new URL(String(args[0]),location.href).protocol);
    return instance;
  }});
  const context = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function(type,...args) {
    const result = context.call(this,type,...args);
    if (String(type).startsWith("webgl") && result) data.contexts.push(type);
    return result;
  };
  let api;
  Object.defineProperty(window,"maplibregl",{configurable:true,get() {return api;},set(value){
    const TestMap = class extends value.Map {
      constructor(...args) {
        super(...args);
        data.maps.push(this);
        this.on("error",event=>data.errors.push(event.error?.message||"Map error"));
      }
    };
    api = Object.assign({},value,{Map:TestMap});
  }});
  addEventListener("securitypolicyviolation",e=>data.csp.push(e.violatedDirective));
  addEventListener("error",e=>data.errors.push(e.message || "page error"));
  addEventListener("unhandledrejection",e=>data.errors.push(String(e.reason)));
}
const view = () => page.evaluate(() => {
  const d = window.__appBuilderWitness;
  const map = d.maps.at(-1);
  const chart = [...document.querySelectorAll("[_echarts_instance_]")].map(elem=>({
    height:elem.clientHeight,width:elem.clientWidth,
    series:window.echarts?.getInstanceByDom(elem)?.getOption().series?.map(s=>s.type)||[]
  }));
  const style = map?.getStyle();
  const layers = (style?.layers||[]).filter(l=>style.sources?.[l.source]?.type==="geojson").map(l=>({
    id:l.id,type:l.type,visible:map.getLayoutProperty(l.id,"visibility")!=="none",
    features:map.queryRenderedFeatures({layers:[l.id]}).length
  }));
  const vectorLayers=(style?.layers||[]).filter(layer=>style.sources[layer.source]?.type==="vector").map(layer=>layer.id);
  const vectorRendered=vectorLayers.length ? map.queryRenderedFeatures({layers:vectorLayers}).length : 0;
  return {vectorRendered,worker:d.workers, mapLoaded:!!map?.loaded(), mapCount:d.maps.length,
    longitude:map?.getCenter().lng,latitude:map?.getCenter().lat,zoom:map?.getZoom(),
    mapCss:!!document.querySelector(".maplibregl-canvas") &&
      getComputedStyle(document.querySelector(".maplibregl-canvas")).position==="absolute" &&
      [...document.querySelectorAll("style")].some(style=>style.textContent.includes(".maplibregl-canvas") && style.textContent.includes(".maplibregl-ctrl-group")),
    webgl:d.contexts, chart, csp:d.csp, errors:d.errors, layers,
    sources:Object.values(style?.sources||{}).map(s=>s.type),
    text:document.body.innerText.trim().slice(0,20000),scrollWidth:document.documentElement.scrollWidth,width:innerWidth,
    externalScriptOrCss:!!document.querySelector("script[src],link[rel=stylesheet][href]")};
});
const stable = async (predicate, timeout=13000) => {
  const end=Date.now()+timeout;
  let current;
  do {
    current=await view();
    if (predicate(current)) return current;
    await new Promise(resolve=>setTimeout(resolve,120));
  } while (Date.now()<end);
  report.lastView=current;
  throw Error("页面状态等待超时");
};
const renderedTypes = (state, types) => types.every(t=>state.layers.some(l=>l.type===t && l.visible && l.features>0));
try {
  check("sameArtifact", report.artifactSha256 === input.sha256);
  await page.goto("about:blank");
  await page.cdp("Network.enable");
  await page.cdp("Network.setCacheDisabled",{cacheDisabled:true});
  await page.cdp("Network.setBlockedURLs",{urlPatterns:[
    {urlPattern:"https://demotiles.maplibre.org/*",block:input.mode!=="basic"},
    {urlPattern:"http://*",block:true},{urlPattern:"https://*",block:true}
  ]});
  await page.cdp("Page.addScriptToEvaluateOnNewDocument",{source:"("+instrument.toString()+")()"});
  await changeNetwork(true);
  await device(1440,1024);
  await page.goto(pathToFileURL(input.file).href);
  const first = await stable(s=>s.mapLoaded && renderedTypes(s,["circle","line","fill"]));
  report.initial = {...first,text:undefined};
  check("selfContained",!first.externalScriptOrCss);
  check("desktopFits",first.width===1440 && first.scrollWidth<=1441);
  {
    check("syntheticStamp",first.text.includes("合成"));
    check("echartsComboSeries",first.chart.some(c=>c.series.includes("bar")&&c.series.includes("line")&&c.width>0&&c.height>0));
    check("mapCssWorkerWebGL",first.mapCss && first.worker.includes("blob:") && first.webgl.includes("webgl2"));
    check("cspAllowsOnlyNeededResources",first.csp.length === 0);
    check("noExternalRequestsOffline",(await readEvents(),networkRequests().length===0));
    await page.screenshot({path:input.desktop});
    const selects=await page.evaluate(()=>[...document.querySelectorAll("select")].map((select,index)=>({
      index, value:[...select.options].find(option=>option.value==="P2"||/演练监测点二/.test(option.textContent))?.value
    })).filter(x=>x.value!==undefined));
    if (selects.length) {
      await page.selectOption("css=select >> nth="+selects[0].index,{value:selects[0].value});
      const query=await page.evaluate(()=>[...document.querySelectorAll("button")].find(button=>/^查询$/.test(button.innerText.trim()))?.innerText);
      if (query) await page.click('loc=role:button[name="查询"]');
    } else {
      const pointControl=await page.evaluate(()=>[...document.querySelectorAll("button")].find(e=>/P2|演练监测点二/.test(e.innerText))?.innerText.trim());
      if (pointControl) await page.click('loc=role:button[name="'+pointControl+'"]');
      else throw Error("未找到可独立操作的点位筛选");
    }
    const target = await stable(state=>Math.abs(state.longitude-116.41)<0.003 && Math.abs(state.latitude-39.93)<0.003);
    check("queryAndMapLink",target.text.includes("11.48")&&target.text.includes("5.2"));
    const reset=await page.evaluate(()=>[...document.querySelectorAll("button")].find(button=>/^重置$/.test(button.innerText.trim()))?.innerText);
    if (reset) await page.click('loc=role:button[name="重置"]');
    await page.click(input.boundary);
    let toggled=await stable(s=>s.layers.some(l=>l.type==="fill" && !l.visible));
    check("boundaryToggle", !toggled.layers.some(l=>l.type==="fill"&&l.visible&&l.features>0));
    await page.click(input.boundary);
    await stable(s=>renderedTypes(s,["fill"]));
    await changeNetwork(false);
    await page.click(input.online);
    const online=await stable(s=>s.mapLoaded && s.sources.includes("vector") && renderedTypes(s,["circle","line","fill"]),24000);
    report.online={...online,text:undefined};
    await readEvents();
    const released=networkRequests();
    const responses=logs.filter(e=>e.method==="Network.responseReceived"&&e.params?.response?.url?.startsWith("https://demotiles.maplibre.org/"));
    report.testBasemap = {requests:released.length, successfulResponses:responses.filter(e=>e.params.response.status===200).length};
    check("approvedTestBasemap",released.length>0 && released.every(e=>e.params.request.url.startsWith("https://demotiles.maplibre.org/")) && report.testBasemap.successfulResponses>0);
    check("onlineLayerOverlay",renderedTypes(online,["circle","line","fill"]));
    const rendered=await stable(s=>s.vectorRendered>0);
    check("realVectorBasemapDrawn",rendered.vectorRendered>0);
    report.testBasemap.renderedFeatures=rendered.vectorRendered;
    await page.screenshot({path:input.testBasemap});
    await page.click(input.online);
    await changeNetwork(true);
    const back=await stable(s=>s.mapLoaded&&!s.sources.includes("vector")&&renderedTypes(s,["circle","line","fill"]));
    check("returnToOfflineBasemap",back.vectorRendered===0);
  }
  await device(390,844);
  const mobile = await stable(state=>state.width===390 && state.chart.some(c=>c.width<390&&c.height>0));
  check("mobileFits",mobile.scrollWidth<=391);
  check("chartsResize",mobile.chart.some(c=>c.width<390&&c.height>0));
  await page.screenshot({path:input.mobile});
  check("noBrowserErrors",mobile.csp.length===0 && mobile.errors.length===0);
  report.result = "PASS";
} catch(e) {
  report.failure = String(e);
  if (!report.lastView) report.lastView=await view().catch(()=>null);
  if (input.failureScreenshot) await page.screenshot({path:input.failureScreenshot}).catch(()=>null);
} finally {
  await readEvents().catch(()=>{});
  report.networkCount=networkRequests().length;
  await fs.writeFile(input.report,JSON.stringify(report,null,2)+"\n",{mode:0o600});
  console.log(JSON.stringify({...report,lastView:report.lastView&&{...report.lastView,text:undefined}}));
  await task.finish({keep:[]});
}
