from portfolio_lab.analysis import analyse
from portfolio_lab.guide import build_document, guide_filename, render_guide, render_pdf


def _spec():
    return {
        "name": "Lesson mix",
        "market": "US",
        "tickers": ["AAPL", "MSFT", "BND"],
        "weights": {"AAPL": 0.3, "MSFT": 0.3, "BND": 0.4},
        "strategy": "min_variance",
        "window": "1y",
        "risk_free_rate": 0.04,
        "max_weight": 0.5,
        "include_cash": True,
        "cash_yield": 0.04,
        "cash_weight": None,
        "expected_return_overrides": {"AAPL": 0.08},
    }


def test_guide_explains_the_current_numbers_and_their_limits():
    spec = _spec()
    result = analyse(spec)
    document = build_document(spec, result)
    text = document["intro"] + " " + " ".join(document["inputs"])
    for section in document["sections"]:
        text += " " + section["title"]
        for _kind, part in section["parts"]:
            text += " " + part

    volatility = f"{result['portfolio']['volatility'] * 100:.2f}%"
    assert volatility in text
    assert "AAPL" in text
    assert "8.00%" in text
    assert "What you should not conclude" in text
    assert "not financial advice" in document["disclaimer"]
    assert "buy or sell" in document["disclaimer"]

    pdf = render_pdf(document)
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 4000
    assert guide_filename("Lesson mix") == "Lesson-mix-explained-guide.pdf"


def test_render_guide_returns_a_pdf_for_a_feasible_mix():
    pdf, filename = render_guide(_spec())
    assert filename == "Lesson-mix-explained-guide.pdf"
    assert pdf.startswith(b"%PDF")
