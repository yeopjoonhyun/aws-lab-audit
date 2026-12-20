const $ = id => document.getElementById(id);
const callback = location.origin + "/callback";
const names = {ebs:"EBS 볼륨",nat:"NAT 게이트웨이",eip:"Elastic IP",snapshot:"EBS 스냅샷"};
const labels = {review:"점검 대상", retained:"유지 예외", in_use:"연결됨", unknown:"상태 확인 필요"};
const stamp = run => new Date(run.split("#")[0]).toLocaleString("ko-KR", {
  timeZone:"Asia/Seoul",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",
  second:"2-digit",hourCycle:"h23"
});
let config, token, runs = [], selected = [];

function encode(bytes) {
  return btoa(String.fromCharCode(...bytes)).replaceAll("+","-").replaceAll("/","_").replace(/=+$/, "");
}

async function login() {
  const verifier = encode(crypto.getRandomValues(new Uint8Array(48)));
  const state = crypto.randomUUID();
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier));
  sessionStorage.setItem("pkce", JSON.stringify({verifier,state}));
  const query = new URLSearchParams({client_id:config.client,redirect_uri:callback,state,
    response_type:"code",scope:"openid audit/read audit/scan",
    code_challenge_method:"S256",code_challenge:encode(new Uint8Array(hash))});
  location.assign(config.domain + "/oauth2/authorize?" + query);
}

async function authorize() {
  const query = new URLSearchParams(location.search);
  history.replaceState(null,"","/");
  const pending = JSON.parse(sessionStorage.getItem("pkce"));
  sessionStorage.removeItem("pkce");
  if (!pending || pending.state !== query.get("state") || !query.get("code"))
    throw Error("로그인 요청을 확인할 수 없습니다. 다시 로그인하세요.");
  const result = await fetch(config.domain+"/oauth2/token", {method:"POST",
    body:new URLSearchParams({grant_type:"authorization_code",client_id:config.client,
      redirect_uri:callback,code:query.get("code"),code_verifier:pending.verifier})});
  if (!result.ok) throw Error("로그인 코드가 만료됐습니다. 다시 로그인하세요.");
  token = (await result.json()).access_token;
}

async function api(path,body) {
  const headers = {Authorization:"Bearer "+token};
  if (body) headers["Content-Type"]="application/json";
  const r = await fetch(config.api+path,{headers,method:body?"POST":"GET",
    body:body ? JSON.stringify(body) : undefined});
  if (r.status === 401) token = null;
  if (!r.ok) throw Error(({401:"세션이 만료됐습니다. 다시 로그인하세요.",
    403:"이 작업을 실행할 권한이 없습니다.",404:"이력이 만료됐거나 없습니다. 이력을 새로고침하세요.",
    409:"선택한 보고서를 비교할 수 없습니다."})[r.status] || "요청에 실패했습니다. 이력을 확인하세요.");
  return r.json();
}

function node(tag,text,cls="") {
  const n = document.createElement(tag);
  n.textContent = text;
  n.className = cls;
  return n;
}

function display(report) {
  const rows = [];
  function add(name,item,label,style,evidence) {
    const row = node("details","");
    const head = node("summary","","grid");
    const title = node("span","");
    title.append(node("b",name),node("small",item?.id || "유형 전체"));
    head.append(title,node("span",label,"badge "+style));
    row.append(head,node("p",evidence));
    rows.push(row);
  }
  let review = 0, unavailable = 0, gone = 0;
  for (const [kind,group] of Object.entries(report.changes || report.scans)) {
    const name = names[kind];
    if (group.status === "unknown") {
      unavailable++;
      add(name,null,"조회 불가","unknown",group.error || group.before+" → "+group.after);
      continue;
    }
    function present(item,change="") {
      if (item.status==="review") review++;
      add(name,item,change+labels[item.status],item.status==="review"?"review":"kept",item.evidence);
    }
    for (const item of group.resources || group.unchanged) present(item);
    for (const item of group.added || []) present(item,"신규 · ");
    for (const pair of group.changed || []) present(pair.after,labels[pair.before.status]+" → ");
    for (const item of group.no_longer_visible || []) {
      gone++;
      add(name,item,"범위에서 사라짐","gone","이전 근거 · "+item.evidence);
    }
  }
  $("counts").textContent = "확인된 점검 대상 "+review+"건 · 조회 불가 "+unavailable+"개 유형"+
    (report.changes ? " · 범위에서 사라짐 "+gone+"건":"");
  $("rows").replaceChildren(...rows);
  if (!rows.length) $("rows").append(node("p",report.changes ?
    "두 시점 모두 이 범위에서 조회된 리소스가 없습니다." : "이 범위에서 조회된 리소스가 없습니다.","empty"));
}

async function show() {
  $("timeline").replaceChildren();
  for (const run of runs) {
    const btn = node("button",stamp(run));
    btn.setAttribute("aria-pressed",selected.includes(run));
    if (selected.includes(run)) btn.append(node("span","✓"));
    btn.onclick = () => work(async()=>{
      selected = selected.includes(run) ? selected.filter(id=>id!==run) :
        selected.length===2 ? [run] : [...selected,run].sort();
      await show();
    });
    $("timeline").append(btn);
  }
  $("heading").textContent = selected.map(stamp).join(" → ") || "점검 이력";
  $("rows").replaceChildren();
  $("counts").textContent = "";
  if (!selected.length) {
    $("counts").textContent = runs.length ? "확인할 실행을 선택하세요." : "아직 이력이 없습니다. 새 점검을 실행하세요.";
    return;
  }
  const [before,after] = selected;
  display(await (after ? api("/comparisons",{before,after}) : api("/runs/"+encodeURIComponent(before))));
}

async function refresh() {
  runs = (await api("/runs")).runs;
  selected = runs.slice(0,2).reverse();
  await show();
}

async function work(task) {
  $("status").className = "";
  $("status").textContent = "요청을 처리하고 있습니다…";
  $("workspace").inert = true;
  $("scan").disabled = true;
  try {
    await task();
    $("status").textContent = token ? "최근 실행 "+runs.length+"건 · 한 시점을 선택하면 상세 결과가 표시됩니다." :
      "운영자 계정으로 로그인하면 실제 AWS 점검 이력을 확인할 수 있습니다.";
  } catch (error) {
    $("status").className = "error";
    $("status").textContent = error instanceof TypeError ? "연결을 확인하고 다시 시도하세요." : error.message;
  } finally {
    $("workspace").inert = false;
    $("scan").disabled = false;
    $("workspace").hidden = $("scan").hidden = $("logout").hidden = !token;
    $("login").hidden = !!token || !config;
    if (!token) for (const id of ["timeline","heading","counts","rows"]) $(id).replaceChildren();
  }
}

$("login").onclick = login;
$("logout").onclick = () => {
  token = null;
  location.replace(config.domain+"/logout?"+new URLSearchParams({client_id:config.client,logout_uri:location.origin+"/"}));
};
$("reload").onclick = () => work(refresh);
$("scan").onclick = () => work(async()=>{ await api("/scans",{}); await refresh(); });
work(async()=>{
  config = await (await fetch("/settings")).json();
  $("project").textContent = config.project;
  if (location.pathname==="/callback") { await authorize(); await refresh(); }
});
