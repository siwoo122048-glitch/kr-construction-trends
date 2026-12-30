"""한국은행 ECOS에서 회사채(3년, AA-) 월평균 금리를 받아 data/bond_yield_monthly.csv 에 덧붙인다.

ECOS가 공개한 체험용 인증키(sample)를 쓰므로 한 번에 10달까지만 받는다. 매달 돌리면 충분하다.
받지 못하면 저장된 자료를 그대로 두고 실패로 끝난다.
"""
import csv
import datetime
import json
import os
import urllib.request

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "bond_yield_monthly.csv")

rates = {r["month"]: r["yield"] for r in csv.DictReader(open(PATH, encoding="utf-8"))}
today = datetime.date.today()
now = today.year * 12 + today.month - 1
ym = lambda n: f"{n // 12}{n % 12 + 1:02d}"
# 이번 달은 평균이 아직 정해지지 않아 지난달까지만 받는다
url = f"https://ecos.bok.or.kr/api/StatisticSearch/sample/json/kr/1/10/721Y001/M/{ym(now - 10)}/{ym(now - 1)}/7020000"
rows = json.load(urllib.request.urlopen(url, timeout=30))["StatisticSearch"]["row"]
for r in rows:
    assert r["ITEM_NAME1"].startswith("회사채(3년"), r["ITEM_NAME1"]
    rates[f"{r['TIME'][:4]}-{r['TIME'][4:]}"] = float(r["DATA_VALUE"])
with open(PATH, "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f, lineterminator="\n")
    w.writerow(["month", "yield"])
    w.writerows(sorted(rates.items()))
print("회사채 금리:", max(rates), rates[max(rates)])
