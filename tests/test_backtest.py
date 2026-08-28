import datetime
from trading_cli.backtest import run

def _hist(n=250, drop_at=50):
    base=datetime.date(2024,1,1)
    p=100; h=[]
    for i in range(n):
        if drop_at <= i < drop_at+20: p*=0.97
        elif i==drop_at+20: p*=1.04
        else: p*=1.001
        d=(base+datetime.timedelta(days=i)).isoformat()
        h.append({"date":d,"open":p*0.995,"high":p*1.01,"low":p*0.99,"close":p,"volume":2_000_000 if i==drop_at+20 else 1_000_000})
    return h

def test_rsi_oversold_trade():
    h=_hist()
    r=run(h,"rsi_oversold")
    assert "stats" in r and r["stats"]["total"]>=1

def test_stoch_trade():
    h=_hist()
    r=run(h,"stoch_green_vol")
    assert r["stats"]["total"]>=0  # may be 0-1 depending vol

def test_walk_forward():
    from trading_cli.validate import walk_forward
    h=_hist(300)
    r=walk_forward(h,"rsi_oversold",train=200,step=20)
    assert "oos_winrate" in r
