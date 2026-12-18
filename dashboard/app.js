const el = id => document.getElementById(id);
const kinds = {ebs:"EBS 볼륨", eip:"Elastic IP", nat:"NAT 게이트웨이", snapshot:"EBS 스냅샷"};
const labels = {review:"점검 대상", retained:"유지 예외", in_use:"연결됨", unknown:"상태 확인 필요"};
const categories = {review:"점검 대상 잔존", unknown:"조회 불가", gone:"범위에서 사라짐", kept:"기타 유지"};
const time = i => new Date(data.runs[i].report.scanned_at).toLocaleTimeString("ko-KR", {
  hour:"2-digit", minute:"2-digit", hourCycle:"h23", timeZone:"Asia/Seoul"
});
const esc = value => String(value).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
let selected = [0,2], filter = "all";

function selectRun(i) {
  if (selected.includes(i)) selected = selected.filter(n => n !== i);
  else if (selected.length === 2) selected = [i];
  else selected = [...selected, i].sort((a,b) => a-b);
  filter = "all";
  render();
  el("timeline").querySelector('[data-run="'+i+'"]').focus({preventScroll:true});
}

function results(a,b) {
  const rows = [];
  for (const [kind,change] of Object.entries(data.pairs[a+"-"+b])) {
    const name = kinds[kind];
    if (change.status === "unknown") {
      const errors = [change.before,change.after].map((v,i) =>
        v === "ok" ? "조회 성공" : esc(v));
      rows.push({name,category:"unknown",id:"유형 전체",from:errors[0],to:errors[1],
        detail:"두 시점 중 한 번이라도 조회에 실패하면 리소스 변화를 판단할 수 없습니다. 조회 권한을 확인하고 다시 점검하세요."});
      continue;
    }
    for (const item of change.no_longer_visible) {
      rows.push({name,category:"gone",id:item.id,from:labels[item.status],to:"미조회",
        detail:"이전 근거 · "+item.evidence+" / 이후에는 같은 범위에서 조회되지 않았습니다."});
    }
    // The demo fixtures have no newly added or reclassified resources.
    for (const item of change.unchanged) {
      rows.push({name,category:item.status === "review" ? "review":"kept",id:item.id,
        from:labels[item.status],to:labels[item.status],detail:item.evidence});
    }
  }
  const rank = Object.keys(categories);
  return rows.sort((x,y) => rank.indexOf(x.category)-rank.indexOf(y.category));
}

function render() {
  const [a,b] = selected;
  el("timeline").innerHTML = data.runs.map(({title,report},i) => {
    const scans = Object.values(report.scans);
    const n = scans.flatMap(s => s.resources).filter(x => x.status === "review").length;
    const failed = scans.some(s => s.status === "unknown");
    return `<button data-run="${i}" aria-pressed="${selected.includes(i)}">
      <span class="marker">${selected.includes(i) ? "✓":""}</span>
      <span><b>${time(i)}</b> ${title}<small>점검 대상 ${n}건${failed ? " · 1개 유형 조회 불가":""}</small></span>
    </button>`;
  }).reverse().join("");
  el("hint").textContent = selected.length === 2 ? "선택한 시점을 누르면 해제됩니다." :
    selected.length ? "한 시점을 더 선택하세요." : "두 시점을 선택하세요.";
  if (b === undefined) {
    el("summary").textContent = "비교할 두 시점을 선택하세요.";
    el("rows").replaceChildren();
    el("filters").replaceChildren();
    return;
  }
  const rows = results(a,b);
  const count = key => rows.filter(r => r.category === key).length;
  el("summary").innerHTML = `<h2>${time(a)} <span>→</span> ${time(b)}</h2>
  <p>비교 가능한 항목 중 점검 대상 <b>${count("review")}건</b>${count("unknown") ?
    " <strong>"+count("unknown")+"개 유형은 비교할 수 없습니다.</strong>":" · 모든 유형 조회 성공"}</p>`;
  el("filters").innerHTML = Object.entries({all:"전체",...categories}).map(([k,label]) =>
    `<button data-key="${k}" aria-pressed="${filter === k}">${label} ${k === "all" ? rows.length : count(k)}</button>`).join("");
  const shown = rows.filter(r => filter === "all" || r.category === filter);
  el("rows").innerHTML = shown.length ? `<div class="grid head"><span>리소스</span><span>이전 · ${time(a)}</span><span>이후 · ${time(b)}</span><span>비교 결과</span></div>`+
    shown.map(r => `<details><summary class="grid">
    <span><b>${r.name}</b><small>${esc(r.id)}</small></span>
    <span class="from">${r.from}</span><span class="to">${r.to}</span>
    <span class="badge ${r.category}">${categories[r.category]}</span>
    </summary><p>${esc(r.detail)}</p></details>`).join("") : '<p class="empty">해당하는 결과가 없습니다.</p>';
}

el("timeline").onclick = e => {
  const button = e.target.closest("button");
  if (button) selectRun(Number(button.dataset.run));
};
el("filters").onclick = e => {
  const button = e.target.closest("button");
  if (!button) return;
  filter = button.dataset.key;
  render();
  el("filters").querySelector('[aria-pressed="true"]').focus({preventScroll:true});
};
el("reset").onclick = () => { selected = [0,2]; filter = "all"; render(); };
render();
