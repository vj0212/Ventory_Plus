"""Shift report: fields the dialog renders; email sends once then 429s for 60 s."""

STORE = "suburb"


def _reset_report_rate_limit():
    from lib.hub import get_hub

    get_hub().last_report_sent.clear()


def test_shift_report_fields(client):
    resp = client.get("/api/report/shift", params={"store": STORE})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    for field in ("waste_saved", "promotions_run", "stockouts_prevented", "revenue",
                  "margin_uplift", "lost_sales_avoided", "store_name"):
        assert field in body, body


def test_shift_report_unknown_store_404(client):
    resp = client.get("/api/report/shift", params={"store": "mars"})
    assert resp.status_code == 404, resp.text


def test_email_shift_report_sent_then_rate_limited(client):
    _reset_report_rate_limit()
    first = client.post("/api/report/shift/email", params={"store": STORE})
    assert first.status_code == 200, first.text
    assert first.json().get("status") == "sent", first.json()

    second = client.post("/api/report/shift/email", params={"store": STORE})
    assert second.status_code == 429, second.text
