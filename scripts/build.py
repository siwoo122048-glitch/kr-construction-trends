"""data/*.csv 와 src/page.html 로 site/index.html (단독 실행 HTML)을 만든다.

가장 최근 자료 달에 맞춰 화면의 날짜 문구, 기준 연도 목록, 전망 구간을 바꾼다.
사용: python scripts/build.py
"""
import csv
import datetime
import glob
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
SITE = os.path.join(ROOT, "site")


def ko(ym):
    return f"{int(ym[:4])}년 {int(ym[5:])}월"


def sub(s, old, new):
    assert old in s, f"템플릿에서 찾지 못함: {old[:60]}"
    return s.replace(old, new)


def build_companies(name, table, meta, fields, call):
    """data/companies/{table}.csv → site/{name}.js(검색·목록용 최근 두 해)와 site/{name}/N.js(500개사씩 연도별 추이).

    커서 회사별 탭을 열 때, 추이는 회사를 고를 때만 불러온다.
    """
    folder = os.path.join(DATA, "companies")
    years = json.load(open(os.path.join(folder, meta), encoding="utf-8"))["years"]
    rows = list(csv.DictReader(open(os.path.join(folder, table), encoding="utf-8")))
    parts = [sorted({t for r in rows if r["field"] == f for t in r.get("parts", "").split("|") if t}) for f in fields]
    comps, history = {}, {}
    for r in rows:
        f, last = fields.index(r["field"]), years.index(int(r["last_year"]))
        at = lambda k, i: r[f"{k}_{years[i]}"] if i >= 0 else ""
        mask = sum(1 << parts[f].index(t) for t in r.get("parts", "").split("|") if t)
        lic = [f, last, at("value", last), at("value", last - 1), at("work", last), at("work", last - 1), r["engineers"], mask or "",
               at("rank", last), at("rank", last - 1)]
        c = comps.setdefault(r["company_id"], [r["company"], r["region"], [], []])
        c[2].append(",".join(map(str, lic)))
        c[3] += [n[5:] for n in r["names"].split("|") if n]
        history.setdefault(r["company_id"], []).append(
            [",".join(r[f"{k}_{y}"] for y in years) for k in ("value", "rank", "work")] + [",".join(r[k] for k in ("perf", "mgmt", "tech", "trust"))])
    dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
    out = dump({"years": years, "fields": fields, "parts": parts,
                "rows": [[n, g, ";".join(ls)] + (["|".join(dict.fromkeys(olds))] if olds else []) for n, g, ls, olds in comps.values()]})
    os.makedirs(os.path.join(SITE, name), exist_ok=True)
    open(os.path.join(SITE, f"{name}.js"), "w", encoding="utf-8").write(f"window.{call}={out};\n")
    hist = list(history.values())
    for n in range(0, len(hist), 500):
        open(os.path.join(SITE, name, f"{n // 500}.js"), "w", encoding="utf-8").write(f"{call}_PART({n // 500},{dump(hist[n:n + 500])});\n")
    print(f"site/{name}.js 생성:", len(comps), "개사", f"{len(out) // 1024}KB")


def main():
    build_companies("companies", "companies.csv", "meta.json", ["토건", "토목", "건축", "산설", "조경"], "COMPANIES")
    build_companies("specialty", "specialty.csv", "specialty_meta.json",
                    ["철근·콘크리트", "지반조성·포장", "실내건축", "금속·창호·지붕", "도장·습식·방수·석공", "조경식재·시설물",
                     "상·하수도", "구조물해체·비계", "철강구조물", "수중·준설", "승강기·삭도", "철도·궤도"], "SPECIALTY")
    raw = {}
    for f in glob.glob(os.path.join(DATA, "*.csv")) + glob.glob(os.path.join(DATA, "manual", "*.csv")) + [os.path.join(DATA, "forecast.json")]:
        name, ext = os.path.splitext(os.path.basename(f))
        raw[name] = {"csv": ext == ".csv", "text": open(f, encoding="utf-8").read()}

    orders = list(csv.DictReader(open(os.path.join(DATA, "orders_monthly.csv"), encoding="utf-8")))
    latest = max(r["month"] for r in orders)
    ly, lm = int(latest[:4]), int(latest[5:])
    # 건축허가·착공과 공사비지수는 수주·기성보다 늦게 나온다. 처음 화면은 모든 지표가 나온 달로 연다
    last = lambda name: max(r["month"] for r in csv.DictReader(open(os.path.join(DATA, name), encoding="utf-8")))
    late = {"건축허가·착공": last("permit_start_monthly.csv"), "공사비지수": last("cost_index_monthly.csv")}
    first = min(latest, *late.values())
    fy, fm = int(first[:4]), int(first[5:])
    # KOSIS 자료를 마지막으로 받은 날 (fetch_kosis.py 가 기록)
    today = datetime.date.fromisoformat(open(os.path.join(DATA, "fetched.txt"), encoding="utf-8").read().strip())

    s = open(os.path.join(ROOT, "src", "page.html"), encoding="utf-8").read()
    behind = [f"{k}는 {int(v[5:])}월" for k, v in late.items() if v < latest]
    if len({v for v in late.values()}) == 1 and behind:
        behind = [f"건축허가·착공·공사비지수는 {int(first[5:])}월"]
    s = sub(s, "DATA_TO", f"수주·기성은 {ko(latest)}, {', '.join(behind)}까지 반영" if behind else f"KOSIS 월별 자료는 {ko(latest)}까지 반영")
    years = "".join(f"<option>{y}</option>" for y in range(ly, int(min(r["month"] for r in orders)[:4]), -1))
    s = sub(s, "<option>2026</option><option>2025</option><option>2024</option><option>2023</option><option>2022</option><option>2021</option><option>2020</option><option>2019</option><option>2018</option><option>2017</option>", years)
    fc = json.load(open(os.path.join(DATA, "forecast.json"), encoding="utf-8"))
    test = fc["test"]
    raw["forecast_years"] = {"csv": False, "text": json.dumps({"rows": fc["years"]}, ensure_ascii=False)}
    worse = test["mape"] > test["naive"]
    s = sub(s, "TEST_TEXT", f"{ko(test['from'])}부터 매달 그때까지의 자료로만 1년 뒤를 추정해 보니 실제와 평균 {test['mape']}% 어긋났습니다. "
            f"작년 값을 그대로 쓸 때의 {test['naive']}%보다 오차가 {'큽니다' if worse else '작습니다'}. 증가·감소 방향을 맞힌 경우는 {test['direction']}%였습니다.")
    s = sub(s, "BOND_TO", ko(fc["bond_to"]))
    s = sub(s, "const DRILL = null;", "const DRILL = " + open(os.path.join(DATA, "sigungu_map.json"), encoding="utf-8").read().strip() + ";")
    s = sub(s, "const MAP = null;", "const MAP = " + open(os.path.join(DATA, "korea_map.json"), encoding="utf-8").read().strip() + ";")
    s = sub(s, "const LATEST = '2026-10';", f"const LATEST = '{latest}';")
    s = sub(s, "let y = +(p.ref_year || 2026), m = +(p.ref_month || 10);", f"let y = +(p.ref_year || {fy}), m = +(p.ref_month || {fm});")
    s = sub(s, "if (ref > LATEST) { ref = LATEST; y = 2026; m = 10; }", f"if (ref > LATEST) {{ ref = LATEST; y = {ly}; m = {lm}; }}")
    s = sub(s, "const defaults = { ref_year: '2026', ref_month: '10',", f"const defaults = {{ ref_year: '{fy}', ref_month: '{fm}',")

    shim = """
const RAW=__RAW__;
const draws={},calcs={};let params={ref_year:'__LY__',ref_month:'__LM__',work:'0',owner:'전체'};
function rows(id){const r=RAW[id];if(r.csv){return d3.csvParse(r.text).map(o=>{for(const k in o) if(o[k]==='') o[k]=null; return o;});} return JSON.parse(r.text).rows;}
const cache={};
window.dash={colors:['var(--c0)','var(--c1)','var(--c2)','var(--c3)','var(--c4)'],
data(id){ if(RAW[id]){ if(!cache[id]) cache[id]=rows(id); return {status:'ok',data:cache[id]}; } if(calcs[id]){const c=calcs[id];return {status:'ok',data:c.fn(...c.inputs.map(i=>dash.data(i).data))};} return {status:'missing',data:[]};},
calc(id,o){calcs[id]=o}, onData(f){f()}, params(){return params}, setParams(o){Object.assign(params,o);Object.keys(draws).forEach(run);}, setLink(){},
draw(n,fn){ if(fn) draws[n]=fn; else run(n); } };
function run(n){document.querySelectorAll('[data-draw="'+n+'"]').forEach(el=>{try{draws[n](el)}catch(e){console.error('draw '+n+': '+e.stack)}})}
window.addEventListener('DOMContentLoaded',()=>{const root=document.getElementById('dash-root');root.innerHTML=PAGE;
root.querySelectorAll('script').forEach(s=>{(0,eval)(s.textContent)});
Object.keys(draws).forEach(run);let t;window.addEventListener('resize',()=>{clearTimeout(t);t=setTimeout(()=>Object.keys(draws).forEach(run),150)});});
const PAGE=__PAGE__;
"""
    esc = lambda o: json.dumps(o, ensure_ascii=False).replace("</", "<\\/")
    shim = shim.replace("__RAW__", esc(raw)).replace("__PAGE__", esc(s)).replace("__LY__", str(fy)).replace("__LM__", str(fm))
    css = open(os.path.join(ROOT, "src", "theme.css"), encoding="utf-8").read()
    d3 = open(os.path.join(ROOT, "vendor", "d3.min.js"), encoding="utf-8").read()
    html = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>국내 건설시장 동향 대시보드</title><style>{css}</style><script>{d3}</script><script>{shim}</script></head>
<body><div id="dash-root"></div><p class="foot">자료: KOSIS(국가데이터처·국토교통부·한국건설기술연구원), 한국은행, 대한건설협회·대한전문건설협회 시공능력평가 공시 · {today.isoformat()} 자동 갱신</p></body></html>"""
    os.makedirs(SITE, exist_ok=True)
    open(os.path.join(SITE, "index.html"), "w", encoding="utf-8").write(html)
    print("site/index.html 생성:", latest, f"{len(html) // 1024}KB")


if __name__ == "__main__":
    main()
