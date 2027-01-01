"""Alt-data parsers and store, on synthetic snippets (no network)."""
import io
import json
import zipfile

import pandas as pd
import pytest

from quantscreen.altdata import calendar, congress, contracts, http, insider
from quantscreen.altdata.store import AltStore


# ---------------------------------------------------------------- http: the contact email only goes to SEC / BLS
def test_contact_email_only_for_sec_and_bls(monkeypatch):
    monkeypatch.setattr(http, "load_dotenv", lambda: None)
    monkeypatch.setenv("QS_CONTACT_EMAIL", "someone@example.com")
    assert "someone@example.com" in http.user_agent("https://www.sec.gov/x.zip")
    assert "someone@example.com" in http.user_agent("https://www.bls.gov/schedule/x.ics")
    for url in ("https://api.usaspending.gov/api/v2/", "https://disclosures-clerk.house.gov/x", "https://evilsec.gov.example.com/"):
        assert "someone@example.com" not in http.user_agent(url)
    monkeypatch.delenv("QS_CONTACT_EMAIL")
    with pytest.raises(http.NeedsContact):
        http.user_agent("https://www.sec.gov/x.zip")


# ---------------------------------------------------------------- calendar
FOMC_HTML = """<div class="panel"><div class="panel-heading"><h4><a id="1">2026 FOMC Meetings</a></h4></div>
<div class="row fomc-meeting"><div class="fomc-meeting__month"><strong>January</strong></div>
<div class="fomc-meeting__date">27-28</div></div>
<div class="row fomc-meeting"><div class="fomc-meeting__month"><strong>Apr/May</strong></div>
<div class="fomc-meeting__date">30-1*</div></div></div>"""


def test_parse_fomc_last_day_2pm_et():
    df = calendar.parse_fomc(FOMC_HTML)
    assert list(df["ts_utc"]) == ["2026-01-28T19:00:00+00:00", "2026-05-01T18:00:00+00:00"]  # EST then EDT
    assert df["name"].iloc[1] == "FOMC decision + projections"


def test_parse_bls_ics_keeps_market_movers_only():
    ics = ("BEGIN:VEVENT\nDTSTART;TZID=US-Eastern:20261110T083000\nSUMMARY:Consumer Price Index\nEND:VEVENT\n"
           "BEGIN:VEVENT\nDTSTART;TZID=US-Eastern:20261111T100000\nSUMMARY:Real Earnings\nEND:VEVENT\n")
    df = calendar.parse_bls_ics(ics)
    assert list(df["name"]) == ["CPI"] and df["ts_utc"].iloc[0] == "2026-11-10T13:30:00+00:00"


def test_event_risk_window_and_earnings_by_symbol(tmp_path):
    st = AltStore(tmp_path / "a.db")
    st.upsert("events", pd.DataFrame([
        {"kind": "economic", "name": "CPI", "ts_utc": "2026-11-10T13:30:00+00:00", "symbol": "", "source": "bls.gov"},
        {"kind": "earnings", "name": "AAPL earnings", "ts_utc": "2026-11-12T21:00:00+00:00", "symbol": "AAPL", "source": "yahoo"},
        {"kind": "earnings", "name": "ADBE earnings", "ts_utc": "2026-11-12T21:00:00+00:00", "symbol": "ADBE", "source": "yahoo"},
        {"kind": "economic", "name": "CPI", "ts_utc": "2026-12-10T13:30:00+00:00", "symbol": "", "source": "bls.gov"}]))
    names = lambda s: [e["event"] for e in calendar.event_risk(s, "2026-11-06", "2026-11-20", st)]  # noqa: E731
    assert names("ADBE") == ["CPI", "ADBE earnings"]
    assert names("QQQ") == ["CPI", "AAPL earnings"]  # QQQ carries its largest members' earnings


# ---------------------------------------------------------------- insider
def _zip(files: dict) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, rows in files.items():
            z.writestr(n, "\n".join("\t".join(r) for r in rows))
    return b.getvalue()


def test_parse_insider_quarter_keeps_universe_open_market_trades():
    raw = _zip({
        "SUBMISSION.tsv": [["ACCESSION_NUMBER", "FILING_DATE", "DOCUMENT_TYPE", "ISSUERTRADINGSYMBOL"],
                           ["a1", "03-FEB-2016", "4", "msft"], ["a2", "03-FEB-2016", "4", "ZZZZ"], ["a3", "04-FEB-2016", "3", "MSFT"]],
        "NONDERIV_TRANS.tsv": [["ACCESSION_NUMBER", "NONDERIV_TRANS_SK", "TRANS_DATE", "TRANS_CODE", "TRANS_SHARES",
                                "TRANS_PRICEPERSHARE", "TRANS_ACQUIRED_DISP_CD"],
                               ["a1", "1", "01-FEB-2016", "P", "1000", "50", "A"], ["a1", "2", "01-FEB-2016", "M", "5", "1", "A"],
                               ["a2", "3", "01-FEB-2016", "P", "1000", "50", "A"]],
        "REPORTINGOWNER.tsv": [["ACCESSION_NUMBER", "RPTOWNERCIK", "RPTOWNERNAME", "RPTOWNER_RELATIONSHIP", "RPTOWNER_TITLE"],
                               ["a1", "9", "DOE JANE", "Director", ""]]})
    df = insider.parse_quarter(raw, {"MSFT"})
    assert len(df) == 1
    r = df.iloc[0]
    assert (r.symbol, r.code, r.filing_date, r.trans_date, r.value) == ("MSFT", "P", "2016-02-03", "2016-02-01", 50000.0)


def test_quarter_links():
    html = '<a href="/files/x/2016q1_form345.zip">1</a><a href="https://www.sec.gov/y/2026q3_form345.zip">2</a>'
    assert insider.quarter_links(html) == {"2016q1": "https://www.sec.gov/files/x/2016q1_form345.zip",
                                           "2026q3": "https://www.sec.gov/y/2026q3_form345.zip"}


# ---------------------------------------------------------------- congress
def test_parse_ptr_text_old_and_new_layouts():
    old = "Walt Disney Company (DIS)S 01/4/2016 01/4/2016 $15,001 - $50,000 FIlINg STATuS: New"
    new = ("SP Alphabet Inc. - Class A Common\nStock (GOOGL) [OP]\nP 01/14/202501/14/2025 $250,001 -\n$500,000\n"
           "SP Apple Inc. - Common Stock (AAPL)\n[ST]\nS (partial) 12/31/202412/31/2024 $5,000,001 -\n$25,000,000\n"
           "JT Foo Corp (FOO) [ST] P 02/01/2025 02/03/2025 $1,000,001 +")
    a = congress.parse_ptr_text(old)
    assert [(x["ticker"], x["type"], x["amount_low"], x["amount_high"]) for x in a] == [("DIS", "sale", 15001, 50000)]
    b = congress.parse_ptr_text(new)
    assert [(x["ticker"], x["type"], x["asset_type"], x["owner"], x["amount_low"]) for x in b] == [
        ("GOOGL", "purchase", "OP", "SP", 250001), ("AAPL", "sale (partial)", "ST", "SP", 5000001),
        ("FOO", "purchase", "ST", "JT", 1000001)]
    assert b[0]["trans_date"] == pd.Timestamp("2025-01-14") and b[2]["amount_high"] is None


def test_parse_ptr_text_scrambled_capitals():
    # 2014-2018 PDFs extract with odd capitals: "sPapple Inc. (aaPl)P ..."
    t = "amount sPapple Inc. (aaPl)P 02/2/2018 02/2/2018 $100,001 - $250,000 FIlINg sTaTus: New"
    x = congress.parse_ptr_text(t)
    assert [(r["ticker"], r["type"], r["owner"], r["amount_low"]) for r in x] == [("AAPL", "purchase", "SP", 100001)]


def test_parse_house_index_keeps_ptrs():
    xml = ("<FinancialDisclosure><Member><Last>Pelosi</Last><First>Nancy</First><FilingType>P</FilingType>"
           "<StateDst>CA11</StateDst><Year>2025</Year><FilingDate>1/17/2025</FilingDate><DocID>20026590</DocID></Member>"
           "<Member><Last>X</Last><First>Y</First><FilingType>A</FilingType><Year>2025</Year>"
           "<FilingDate>5/1/2025</FilingDate><DocID>1</DocID></Member></FinancialDisclosure>")
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("2025FD.xml", xml)
    df = congress.parse_index(b.getvalue())
    assert list(df["member"]) == ["Nancy Pelosi"] and df["filing_date"].iloc[0] == pd.Timestamp("2025-01-17")


# ---------------------------------------------------------------- contracts
def test_contract_rows_public_date_and_filters():
    res = [{"Recipient Name": "MICROSOFT CORPORATION", "Transaction Amount": 2e7, "Action Date": "2016-09-29",
            "Awarding Agency": "Department of Defense", "internal_id": 1},
           {"Recipient Name": "MICROSOFT CORPORATION", "Transaction Amount": 2e7, "Action Date": "2016-09-29",
            "Awarding Agency": "Department of Veterans Affairs", "internal_id": 2},
           {"Recipient Name": "MICROSOFTISH LLC", "Transaction Amount": 2e7, "Action Date": "2016-09-29", "internal_id": 3},
           {"Recipient Name": "MICROSOFT CORPORATION", "Transaction Amount": 5e6, "Action Date": "2016-09-29", "internal_id": 4}]
    rows = contracts.rows_from(res, "MSFT", ("MICROSOFT CORP",), floor=1e7)
    assert [(r["txn_id"], r["public_date"]) for r in rows] == [("1", "2016-12-28"), ("2", "2016-10-04")]


def test_store_upsert_is_idempotent(tmp_path):
    st = AltStore(tmp_path / "a.db")
    row = pd.DataFrame([{"txn_id": "1", "symbol": "MSFT", "amount": 1.0}])
    st.upsert("contracts", row)
    st.upsert("contracts", row)
    assert len(st.load("contracts")) == 1
    st.log("contracts", "MSFT 2016", 1)
    assert st.fetched("contracts", "MSFT 2016") and not st.fetched("contracts", "MSFT 2017")
    json.dumps(st.load("contracts").to_dict("records"))


def test_snapshot_falls_back_to_committed_file(tmp_path):
    from quantscreen.altdata import snapshot
    st = AltStore(tmp_path / "live.db")
    st.upsert("events", pd.DataFrame([{"kind": "economic", "name": "CPI", "ts_utc": "2099-01-01T13:30:00+00:00",
                                       "symbol": "", "source": "bls.gov"}]))
    snap = tmp_path / "snap.json"
    snapshot.write(st, snap)
    d = snapshot.load_for_site(tmp_path / "missing.db", snap)  # Render: no database, the committed file
    assert d["source"] == "snapshot" and set(d) >= {"events", "insider", "congress", "contracts", "studies", "notes"}
    assert snapshot.load_for_site(tmp_path / "live.db", snap)["source"] == "local database"
    assert snapshot.load_for_site(tmp_path / "missing.db", tmp_path / "none.json") == {}
    newer = json.loads(snap.read_text())
    newer["fetched"] = {**(newer.get("fetched") or {}), "calendar": "2099-01-01T00:00:00+00:00"}
    snap.write_text(json.dumps(newer))
    assert snapshot.load_for_site(tmp_path / "live.db", snap)["source"] == "snapshot"  # the Mac's own copy is behind: use the newer one


def test_api_eventrisk(monkeypatch):
    from fastapi.testclient import TestClient
    import app.server as srv
    now = pd.Timestamp.now(tz="UTC")
    data = {"generated_at": now.isoformat(), "source": "snapshot", "events": [
        {"kind": "economic", "name": "CPI", "ts_utc": (now + pd.Timedelta(days=3)).isoformat(), "symbol": "", "source": "bls.gov"},
        {"kind": "earnings", "name": "MSFT earnings", "ts_utc": (now + pd.Timedelta(days=5)).isoformat(), "symbol": "MSFT", "source": "yahoo"},
        {"kind": "economic", "name": "GDP", "ts_utc": (now + pd.Timedelta(days=40)).isoformat(), "symbol": "", "source": "bea.gov"}]}
    monkeypatch.setattr(srv, "_altdata", lambda: data)
    c = TestClient(srv.app)
    r = c.get("/api/eventrisk?symbol=QQQ&days=14").json()
    assert [e["event"] for e in r["events"]] == ["CPI", "MSFT earnings"] and r["stale"] is False
    assert [e["event"] for e in c.get("/api/eventrisk?symbol=NVDA").json()["events"]] == ["CPI"]


def test_update_cli_runs_every_feed_and_survives_a_failure(monkeypatch, tmp_path):
    from quantscreen.altdata import __main__ as cli, calendar as cal, congress as cg, contracts as ct, insider as ins, store
    ran = []
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "a.db")
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(cal, "update", lambda *a, **k: ran.append("calendar") or {})
    def no_contact(*a, **k):
        ran.append("insider")
        raise http.NeedsContact("no email")
    monkeypatch.setattr(ins, "update", no_contact)
    monkeypatch.setattr(cg, "update", lambda *a, **k: ran.append("congress"))
    monkeypatch.setattr(ct, "update", lambda *a, **k: ran.append("contracts"))
    assert cli.main(["update"]) == 1  # insider failed: reported, the rest still ran
    assert ran == ["calendar", "insider", "congress", "contracts"]
    assert (tmp_path / "ALTDATA.md").exists()


def test_house_index_with_no_ptrs_has_columns():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("2027FD.xml", "<FinancialDisclosure><Member><Last>X</Last><FilingType>A</FilingType></Member></FinancialDisclosure>")
    df = congress.parse_index(b.getvalue())
    assert df.empty and "doc_id" in df.columns
    assert df[df["doc_id"].astype(str).str.startswith("2")].empty


# ---------------------------------------------------------------- daily Form 4s saved until the quarterly file covers them
def _ins(acc, sk, sym="MCHP", day="2026-12-21", code="P", value=1_914_000.0):
    return dict(accession=acc, trans_sk=sk, symbol=sym, filing_date=day, trans_date=day, owner="Doe Jane", owner_cik="0001", title=None,
                relationship="Officer", code=code, acq_disp="A", shares=10.0, price=value / 10, value=value)


def test_live_insider_rows_are_saved_loaded_and_dropped_once_the_quarter_covers_them(tmp_path):
    from quantscreen.altdata import insider_live as IL
    f, a, b = tmp_path / "live.csv.gz", AltStore(tmp_path / "a.db"), AltStore(tmp_path / "b.db")
    a.upsert("insider", pd.DataFrame([_ins("0001-26-1", "L0"), _ins("0001-26-2", "L0", "CRH"), _ins("0001-26-0", "77", "ADI")]))
    assert IL.save(a, f) == 2  # live rows only
    raw = f.read_bytes()
    assert IL.save(a, f) == 2 and f.read_bytes() == raw  # nothing new: same bytes, so no commit
    b.upsert("insider", pd.DataFrame([_ins("0001-26-1", "9078", "MCHP")]))  # the quarterly file has the first filing
    assert IL.load_saved(b, f) == 2
    got = b.load("insider")
    assert sorted(zip(got.accession, got.trans_sk)) == [("0001-26-1", "9078"), ("0001-26-2", "L0")]
    assert got.set_index("symbol").loc["CRH", "owner_cik"] == "0001"  # leading zeros survive the file


def test_site_snapshot_takes_the_daily_filings_without_listing_a_trade_twice():
    from quantscreen.altdata import snapshot
    now = pd.Timestamp("2026-12-30", tz="UTC")
    d = {"insider": [_ins("0001-26-1", "9078", day="2026-09-30")], "congress": ["kept"]}
    saved = pd.DataFrame([_ins("0001-26-1", "L0", day="2026-09-30"), _ins("0001-26-2", "L0", "CRH", "2026-12-29"),
                          _ins("0001-26-3", "L0", "VRT", "2026-12-28", "S", 50_000.0), _ins("0001-26-4", "L0", "OLD", "2026-01-02")])
    out = snapshot.with_live(d, saved, now)
    assert [(r["symbol"], r["trans_sk"]) for r in out["insider"]] == [("CRH", "L0"), ("MCHP", "9078")]  # newest first; small sale and old out
    assert out["congress"] == ["kept"] and len(d["insider"]) == 1
    assert snapshot.with_live(d, saved.head(0), now) is d
