"""건설기성 전망: 민경삼·서만영 「건설수주를 이용한 건설투자 예측」(통계청)의 예측모형Ⅰ을 논문 계수 그대로 계산한다.

사용: python scripts/forecast.py  →  data/forecast.json

1) 기대기성액(식 1): 공사종류별 수주액 × 그달의 표준공정률(표 2)을 모두 더한다.
2) 건설기성(표 3, 모형Ⅰ) = a×기대기성액 + b×(기성/기대기성액, 6개월 전) + c×회사채 금리(6개월 전) + d×기성(12개월 전)

논문에 없어 따로 정한 것
- 공사기간: KOSIS에 공사별 착공·완공일이 없어 논문 표본 557건의 기간 분포(표 1)를 쓴다.
- 식의 형태: 상수항과 단위 설명이 없어, 로그 값의 전년 같은 달 대비 차이로 바꿔 상수항을 없앤다.
- 앞으로의 수주는 1년 전 같은 달, 금리와 물가는 최근 값이 이어진다고 둔다.
- 철도·궤도: 표 2에 인쇄된 계수로는 공정률 합이 100이 아니라 1,118이 되어(오타로 추정) 뺀다.
"""
import csv
import json
import math
import os

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
TEST_FROM = "2011-01"  # 이 달부터 매달, 그때까지의 자료로만 다시 전망해 오차를 잰다

# 표 2 표준공정률: x, x², …, x⁸의 계수 (0은 표의 빈칸)
CURVES = {
    "11": [15.7, -135, 832, -3002, 6236, -7350, 4569, -1165],       # 주택
    "12": [30.4, -411, 2751, -9890, 20232, -23467, 14323, -3567],   # 사무실
    "13": [33.9, -444, 2845, -9541, 17957, -19156, 10817, -2511],   # 공장·창고
    "14": [21.7, -232, 1377, -4539, 8674, -9539, 5579, -1342],      # 학교·관공서
    "15": [30.5, -408, 2736, -9748, 19507, -21933, 12898, -3081],   # 기타 건축
    "21": [13.5, -33.5, 35.4, -14.9],                               # 치산·치수
    "22": [19.6, -75.0, 130.9, -110.5, 35.9],                       # 농림·수산
    "23": [18.2, -107, 330, -514, 389, -115],                       # 도로·교량
    "24": [19.7, -157, 780, -2098, 2997, -2153, 612],               # 항만·공항
    "26": [21.2, -172, 784, -1992, 2810, -2049, 598],               # 상·하수도
    "27": [26.3, -181, 608, -1019, 816, -250],                      # 발전·송전
    "28": [18.2, -133, 751, -2650, 5425, -6234, 3718, -894],        # 토지 조성
    "29": [11.3, 0, -779, 5286, -14594, 19890, -13332, 3519],       # 댐
    "2A": [20.2, 0, -1118, 6555, -16350, 20556, -12828, 3165],      # 기계 설치
    "2C": [13.2, -74, 274, -456, 273, 0, 0, -29],                   # 기타 토목
}
# 표 1 공사기간별 표본 수: (구간 가운데 개월 수, 건수)
DURATIONS = [(6, 177), (18, 157), (30, 145), (42, 56), (57, 22)]
# 표 3 예측모형Ⅰ: 기대기성액, 기성/기대기성액, 회사채 금리, 12개월 전 기성
MODEL = {"building": ("1", 0.0869, 0.0769, -0.0244, 0.9285), "civil": ("2", 0.5575, 0.3079, -0.0070, 0.4518)}


def read(name):
    return list(csv.DictReader(open(os.path.join(DATA, name), encoding="utf-8")))


def num(ym):
    return int(ym[:4]) * 12 + int(ym[5:]) - 1


def ym(n):
    return f"{n // 12}-{n % 12 + 1:02d}"


def progress(curve):
    """수주한 달부터 달마다 진행되는 비율. 공사기간별로 합을 1로 맞춘 뒤(식 7·8) 표본 수로 평균한다."""
    out = [0.0] * max(s for s, _ in DURATIONS)
    total = sum(n for _, n in DURATIONS)
    for s, n in DURATIONS:
        rate = [max(0.0, sum(b * (t / s) ** (i + 1) for i, b in enumerate(curve))) for t in range(1, s + 1)]
        for t, r in enumerate(rate):
            out[t] += n / total * r / sum(rate)
    return out


WEIGHTS = {k: progress(c) for k, c in CURVES.items()}
orders = {k: {} for k in CURVES}
for r in read("orders_monthly.csv"):
    if r["owner"] == "전체" and r["work_code"] in CURVES:
        orders[r["work_code"]][num(r["month"])] = max(0.0, float(r["value"]))
rows = [r for r in read("output_monthly.csv") if r["total"]]
output = {k: {num(r["month"]): float(r[k]) for r in rows} for k in ("total", "building", "civil")}
price = {num(r["month"]): (float(r["public_nominal"]) + float(r["private_nominal"])) / float(r["total"]) for r in rows}
bond = {num(r["month"]): float(r["yield"]) for r in read("bond_yield_monthly.csv")}


def forecast(sector, last, months):
    """last 달까지의 자료만 써서 그 뒤 months달의 기성(불변)을 전망한다."""
    head, a, b, c, d = MODEL[sector]
    known = lambda s, series: series[min(s, last, max(series))]

    def order(k, s):
        while s > last:
            s -= 12
        return orders[k].get(s, 0.0)

    cache = {}

    def expected(s):
        if s not in cache:
            won = sum(w * order(k, s - i) for k in CURVES if k[0] == head for i, w in enumerate(WEIGHTS[k]))
            cache[s] = math.log(won / known(s, price))
        return cache[s]

    z = {m: math.log(v) for m, v in output[sector].items() if last - 36 < m <= last}
    gap = lambda s: z[s] - expected(s)
    for s in range(last + 1, last + months + 1):
        z[s] = (z[s - 12] + a * (expected(s) - expected(s - 12)) + b * (gap(s - 6) - gap(s - 18))
                + c * (known(s - 6, bond) - known(s - 18, bond)) + d * (z[s - 12] - z[s - 24]))
    return {s: math.exp(z[s]) for s in range(last + 1, last + months + 1)}


def yoy(series, m):
    """12개월 누계의 전년 동기 대비 증감률(%)"""
    total = lambda e: sum(series[i] for i in range(e - 11, e + 1))
    return (total(m) / total(m - 12) - 1) * 100


def extend(last, months):
    f = {k: forecast(k, last, months) for k in MODEL}
    f["total"] = {m: f["building"][m] + f["civil"][m] for m in f["civil"]}
    return {k: {**{m: v for m, v in output[k].items() if m <= last}, **f[k]} for k in output}


def main():
    last = max(output["total"])
    # 10월 자료부터는 다음 해 12월까지, 그 전에는 올해 12월까지 (가장 길어도 14개월)
    end = (last // 12 + (2 if last % 12 >= 9 else 1)) * 12 - 1
    months = end - last
    # 되짚기: 전망한 달이 멀수록 오차가 커지므로 달 수별로 과거 오차의 95%를 범위로 쓴다
    errors = {h: [] for h in range(1, months + 1)}
    year = []  # 1년 뒤 12개월 합계: (전망, 실제, 직전 12개월)
    for t in range(num(TEST_FROM), last):
        got = extend(t, max(months, 12))["total"]
        for h in errors:
            if t + h <= last:
                errors[h].append(abs(yoy(got, t + h) - yoy(output["total"], t + h)))
        if t + 12 <= last:
            total = lambda s, e: sum(s[i] for i in range(e - 11, e + 1))
            year.append((total(got, t + 12), total(output["total"], t + 12), total(output["total"], t)))
    half, wide = {}, 0.0
    for h, es in errors.items():
        wide = half[h] = max(wide, sorted(es)[min(len(es) - 1, int(len(es) * 0.95))])
    mean = lambda v: sum(v) / len(v)
    test = {
        "from": TEST_FROM, "n": len(year),
        "mape": round(100 * mean([abs(f / a - 1) for f, a, _ in year]), 1),
        "naive": round(100 * mean([abs(p / a - 1) for _, a, p in year]), 1),
        "direction": round(100 * mean([(f > p) == (a > p) for f, a, p in year])),
    }
    s = extend(last, months)
    out = [{"month": ym(m), "output_yoy": round(yoy(s["total"], m), 2), "kind": "actual"} for m in range(min(output["total"]) + 23, last + 1)]
    out += [{"month": ym(last + h), "output_yoy": round(yoy(s["total"], last + h), 2), "low": round(yoy(s["total"], last + h) - half[h], 2),
             "high": round(yoy(s["total"], last + h) + half[h], 2), "kind": "projection"} for h in half]
    years = []
    for y in range((last + 1) // 12, end // 12 + 1):
        m = y * 12 + 11
        years.append({"year": y, "actual_to": last % 12 + 1 if last // 12 == y else 0, "won": round(sum(s["total"][i] for i in range(m - 11, m + 1)) / 1e4, 1),
                      "low": round(yoy(s["total"], m) - half[m - last], 1), "high": round(yoy(s["total"], m) + half[m - last], 1),
                      **{k: round(yoy(s[k], m), 1) for k in s}})
    json.dump({"rows": out, "years": years, "test": test, "bond_to": ym(max(bond))},
              open(os.path.join(DATA, "forecast.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print("기성 전망:", years, test)


if __name__ == "__main__":
    main()
