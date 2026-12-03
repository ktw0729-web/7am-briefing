import requests, re
UA={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36","Referer":"https://finance.naver.com/"}
U=["https://finance.naver.com/sise/sise_group.naver?type=upjong",
"https://fchart.stock.naver.com/sise.nhn?symbol=005930&timeframe=day&count=8&requestType=0",
"https://m.stock.naver.com/api/stocks/industry?page=1&pageSize=100",
"https://m.stock.naver.com/api/index/KOSPI/price?pageSize=8&page=1",
"https://api.stock.naver.com/chart/domestic/index/KOSPI?periodType=dayCandle&count=8",
"https://finance.naver.com/sise/sise_index_day.naver?code=KOSPI",
]
for u in U:
    try:
        r=requests.get(u,headers=UA,timeout=20); t=r.content.decode(r.encoding if "naver.com/sise" in u else "utf-8","replace") if "finance.naver.com" in u else r.text
        print("\n###",u,r.status_code,len(t)); print(re.sub(r"\s+"," ",t)[:700])
    except Exception as e: print("\n###",u,"ERR",str(e)[:150])
