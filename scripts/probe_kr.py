import requests, re
UA={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36","Referer":"https://m.stock.naver.com/"}
U=["https://m.stock.naver.com/api/stocks/industry/306?page=1&pageSize=5",
"https://m.stock.naver.com/api/stocks/industry/306",
"https://api.stock.naver.com/chart/domestic/industry/306?periodType=dayCandle&count=8",
"https://api.stock.naver.com/chart/domestic/index/306?periodType=dayCandle&count=8",
"https://m.stock.naver.com/api/index/306/price?pageSize=8&page=1",
"https://m.stock.naver.com/api/stocks/industry/306/price?pageSize=8&page=1",
"https://api.stock.naver.com/chart/domestic/index/KPI200?periodType=dayCandle&count=8",
"https://m.stock.naver.com/api/stocks/industry?page=1&pageSize=100",
]
for u in U:
    try:
        r=requests.get(u,headers=UA,timeout=20); t=r.text
        print("\n###",u,r.status_code,len(t)); print(re.sub(r"\s+"," ",t)[:900] if "pageSize=100" not in u else re.sub(r"\s+"," ",t)[-900:])
    except Exception as e: print("\n###",u,"ERR",str(e)[:150])
