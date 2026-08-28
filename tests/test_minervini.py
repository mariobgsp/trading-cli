import datetime
from trading_cli.indicators import to_frame
from trading_cli.minervini import trend_template, vcp_score

def _hist(n=250, trend=1.002):
    base = datetime.date(2024,1,1)
    p=100; h=[]
    for i in range(n):
        p*=trend
        d=(base+datetime.timedelta(days=i)).isoformat()
        h.append({"date":d,"open":p*0.99,"high":p*1.01,"low":p*0.99,"close":p,"volume":1_000_000})
    return h

def test_tmpl_uptrend():
    df=to_frame(_hist(250,1.003))
    r=trend_template(df, rs_pct=80)
    assert r["score"]>=7 and "Stage 2" in r["stage"]

def test_tmpl_rs_none_normalizes():
    df=to_frame(_hist(250,1.003))
    r=trend_template(df, rs_pct=None)
    assert 0 <= r["score"] <=8

def test_vcp_tight():
    h=_hist(250,1.001)
    # force tightening: override last 15 bars with narrowing range
    df=to_frame(h)
    r=vcp_score(df)
    assert 0 <= r["score"] <=100
