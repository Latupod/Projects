"""Explained PDF guide for the portfolio currently on screen.

The numbers in the file come from the same calculation as the page. Each
section says what a statistic means, shows it on this mix, and separates a
conclusion the figure can support from one it cannot.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

from fpdf import FPDF

from portfolio_lab.analysis import STRATEGIES, analyse

_STRATEGY = dict(STRATEGIES)


def guide_filename(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", name or "").strip("-")
    return f"{slug or 'portfolio'}-explained-guide.pdf"


def render_guide(spec: dict) -> tuple[bytes, str]:
    """Run the current inputs and return PDF bytes plus a download filename."""
    result = analyse(spec)
    if not result.get("ok"):
        raise ValueError(result.get("error") or "This mix cannot be explained until the calculation succeeds.")
    document = build_document(spec, result)
    return render_pdf(document), guide_filename(spec.get("name") or "portfolio")


def build_document(spec: dict, result: dict) -> dict:
    sections = [
        _returns_section(result),
        _historical_return_section(result),
        _expected_return_section(spec, result),
        _volatility_section(result),
        _covariance_section(result),
        _correlation_section(result),
        _component_risk_section(result),
        _sharpe_section(result),
        _drawdown_section(result),
        _best_worst_section(result),
        _dividend_section(result),
        _strategies_section(spec, result),
        _cash_section(spec, result),
        _frontier_section(result),
        _holdings_section(result),
        _conclusion_section(result),
    ]
    return {
        "name": spec.get("name") or "Portfolio",
        "disclaimer": (
            "Educational tool only. These figures describe the prices in the chosen window. "
            "They are not a forecast and not financial advice. Nothing in this guide is an instruction to buy or sell."
        ),
        "intro": _intro(spec, result),
        "inputs": _inputs(spec, result),
        "sections": sections,
    }


def render_pdf(document: dict) -> bytes:
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.set_margins(18, 18, 18)
    pdf.set_title("Portfolio Lab explained guide")
    pdf.set_author("Portfolio Lab")
    pdf.add_page()
    _title_block(pdf, document)
    _heading(pdf, "The portfolio you typed in")
    for paragraph in document["inputs"]:
        _body(pdf, paragraph)
    _heading(pdf, "In this guide")
    for section in document["sections"]:
        _body(pdf, f"- {section['title']}")
    for section in document["sections"]:
        _heading(pdf, section["title"])
        for kind, text in section["parts"]:
            if kind == "label":
                _label(pdf, text)
            else:
                _body(pdf, text)
    return bytes(pdf.output())


def _intro(spec: dict, result: dict) -> str:
    portfolio = result["portfolio"]
    strategy = _STRATEGY.get(spec.get("strategy"), "Your weights")
    return (
        f"This guide explains the statistics on the Portfolio Lab screen, using {document_name(spec)} "
        f"as the worked example. The active strategy is {strategy}. "
        f"On this window the mix has an expected return of {_pct(portfolio['expected_return'])}, "
        f"a historical return of {_pct(portfolio['historical_return'])}, "
        f"and a volatility of {_pct(portfolio['volatility'])}."
    )


def document_name(spec: dict) -> str:
    return spec.get("name") or "this portfolio"


def _inputs(spec: dict, result: dict) -> list[str]:
    portfolio = result["portfolio"]
    lines = [
        (
            f"Market: {result['market']} ({result['currency_label']}). "
            f"Benchmark on the chart: {result['benchmark']['name']}. "
            f"Window: {_window_label(result['window'])}, with {result['observations']} daily returns."
        ),
        (
            f"Risk-free rate: {_pct(result['risk_free_rate'])}. "
            f"Cap on any one holding: {_pct(result['max_weight'], 0)}. "
            f"Active strategy: {_STRATEGY.get(spec.get('strategy'), 'Your weights')}."
        ),
        "Weights used for the figures below: " + _weight_sentence(result) + ".",
    ]
    if result.get("include_cash"):
        lines.append(
            f"Cash is included. The yield you typed is {_pct(result['cash_yield'])}. "
            "Cash is not a downloaded price. Its variance and every covariance with it are zero."
        )
    else:
        lines.append("Cash is not in this mix.")
    overrides = spec.get("expected_return_overrides") or {}
    if overrides:
        typed = ", ".join(f"{ticker} at {_pct(value)}" for ticker, value in overrides.items())
        lines.append(f"You overrode expected return for {typed}. Covariance still comes from history.")
    if portfolio.get("weights_were_scaled"):
        lines.append("The weights you typed did not add up to 100%, so they were scaled to 100% before scoring.")
    if result.get("window_note"):
        lines.append(result["window_note"])
    if result.get("warning"):
        lines.append(result["warning"])
    lines.append(result["annualization_note"])
    lines.append(result["dividend_note"])
    return lines


def _returns_section(result: dict) -> dict:
    return {
        "title": "Price returns and the 252-day year",
        "parts": [
            ("label", "What it means"),
            (
                "body",
                "A simple return is today's price divided by yesterday's price, minus one. "
                "The app uses simple returns because a weight applies to a simple return. "
                "It then multiplies the average daily return by 252, and multiplies every covariance by 252, "
                "to talk about a year of trading days. That is arithmetic annualisation, not a compound growth rate.",
            ),
            ("label", "Your example"),
            (
                "body",
                f"This window has {result['observations']} daily returns. "
                f"The portfolio's average daily return, times 252, is the historical return "
                f"{_pct(result['portfolio']['historical_return'])}.",
            ),
            ("label", "What you can conclude"),
            (
                "body",
                "You can say which convention produced the yearly numbers: simple daily returns, times 252. "
                "Two mixes on this page are comparable because they share that convention and this window.",
            ),
            ("label", "What you should not conclude"),
            (
                "body",
                "You should not treat 252 times a short, noisy average as a forecast of the next year. "
                "A handful of strong days, scaled by 252, can look like an enormous yearly return. "
                "That is the formula, not a promise.",
            ),
        ],
    }


def _historical_return_section(result: dict) -> dict:
    portfolio = result["portfolio"]
    best = _best_asset(result["assets"], "historical_return")
    worst = _worst_asset(result["assets"], "historical_return")
    return {
        "title": "Historical return",
        "parts": [
            ("label", "What it means"),
            (
                "body",
                "Historical return replays the prices in the window. For the portfolio it is the average "
                "daily constant-mix return, times 252. The constant-mix path pretends the weights were put "
                "back to the same values every day. Dividends are not added in.",
            ),
            ("label", "Your example"),
            (
                "body",
                f"The mix returned {_pct(portfolio['historical_return'])} a year on that path. "
                f"Among the holdings, {best['ticker']} had the highest historical return at {_pct(best['historical_return'])}, "
                f"and {worst['ticker']} the lowest at {_pct(worst['historical_return'])}.",
            ),
            ("label", "What you can conclude"),
            (
                "body",
                "You can describe what this mix would have earned in price changes over this window, "
                "if it had been reset to these weights each day with no trading cost.",
            ),
            ("label", "What you should not conclude"),
            (
                "body",
                "You should not conclude that the same return will repeat, or that the holding with the "
                "higher past return is the one to prefer. A high historical return can be a few unusual days.",
            ),
        ],
    }


def _expected_return_section(spec: dict, result: dict) -> dict:
    portfolio = result["portfolio"]
    overrides = spec.get("expected_return_overrides") or {}
    if overrides:
        example = (
            "You replaced at least one historical average before Balanced and Growth ran. "
            + " ".join(_override_sentence(result, ticker, value) for ticker, value in overrides.items())
            + f" The portfolio expected return used in those strategies is {_pct(portfolio['expected_return'])}. "
            f"The historical return on the path is still {_pct(portfolio['historical_return'])}."
        )
        can = (
            "You can see how sensitive Balanced and Growth are to the means you typed. "
            "If those weights move when you edit one override, the strategy was leaning on that number."
        )
    else:
        example = (
            f"You did not type an override, so expected return starts as the historical average. "
            f"For the mix, both are {_pct(portfolio['expected_return'])}."
        )
        can = (
            "You can treat expected return and historical return as the same number on this run, "
            "because nothing was overridden."
        )
    return {
        "title": "Expected return",
        "parts": [
            ("label", "What it means"),
            (
                "body",
                "Expected return is the yearly number the optimiser is allowed to aim at. "
                "It begins as the annualised historical average. An override replaces that average for one holding. "
                "Covariance is not affected.",
            ),
            ("label", "Your example"),
            ("body", example),
            ("label", "What you can conclude"),
            ("body", can),
            ("label", "What you should not conclude"),
            (
                "body",
                "You should not read expected return as a researched forecast. "
                "Maximum Sharpe will follow whatever means it is given, including a number you typed. "
                "Cautious (minimum variance) ignores expected return entirely.",
            ),
        ],
    }


def _volatility_section(result: dict) -> dict:
    portfolio = result["portfolio"]
    equal = _strategy_row(result, "equal")
    cautious = _strategy_row(result, "min_variance")
    comparison = ""
    if equal and equal.get("ok") and cautious and cautious.get("ok"):
        comparison = (
            f" On this same window, equal weight has volatility {_pct(equal['volatility'])} "
            f"and Cautious has volatility {_pct(cautious['volatility'])}."
        )
    return {
        "title": "Volatility and variance",
        "parts": [
            ("label", "What it means"),
            (
                "body",
                "Variance is w transpose times Sigma times w. Volatility is the square root of that number. "
                "It is a typical yearly swing estimated from how these holdings moved together, not a forecast. "
                "Averaging the holdings' own volatilities is a different, larger number, because it ignores diversification.",
            ),
            ("label", "Your example"),
            (
                "body",
                f"Variance is {_num(portfolio['variance'], 6)}. Volatility is {_pct(portfolio['volatility'])}."
                f"{comparison} The equation on the screen is the same arithmetic: each weight times the matching row of Sigma w, then added up.",
            ),
            ("label", "What you can conclude"),
            (
                "body",
                "You can say how widely this constant-mix path moved in the window, and which of the named mixes "
                "had the lower volatility under your cap. A lower volatility here means the past moves were smaller, "
                "after diversification.",
            ),
            ("label", "What you should not conclude"),
            (
                "body",
                "You should not conclude that next year's range will match this percentage, "
                "or that the calmer mix is the better investment. A calm history can hide a risk that did not show up in the window.",
            ),
        ],
    }


def _covariance_section(result: dict) -> dict:
    pair = _extreme_pair(result["math"]["tickers"], result["math"]["covariance"], highest=True)
    example = "Sigma is the annualised sample covariance of these holdings. Sample covariance divides by the number of days minus one."
    if pair:
        example += (
            f" The largest covariance entry off the diagonal is {pair[0]} with {pair[1]} at {_num(pair[2])}. "
            "A large positive entry means those two added to each other's swings."
        )
    return {
        "title": "Covariance",
        "parts": [
            ("label", "What it means"),
            (
                "body",
                "Covariance is the raw material of portfolio variance. The diagonal entries are each holding's own variance. "
                "An off-diagonal entry is how two holdings varied together. The portfolio number is not a cell in the table. "
                "It is the weighted combination of all of the cells.",
            ),
            ("label", "Your example"),
            ("body", example),
            ("label", "What you can conclude"),
            (
                "body",
                "You can explain a portfolio volatility by pointing at the table: high diagonal cells and positive off-diagonal "
                "cells raise w transpose Sigma w. A zero row, such as cash in this model, adds nothing to variance.",
            ),
            ("label", "What you should not conclude"),
            (
                "body",
                "You should not treat one covariance cell as a permanent relationship. "
                + (
                    result["warning"]
                    if result.get("warning")
                    else "The cell is estimated from this window. Change the dates and it can change."
                ),
            ),
        ],
    }


def _correlation_section(result: dict) -> dict:
    high = _extreme_pair(result["math"]["tickers"], result["math"]["correlation"], highest=True)
    low = _extreme_pair(result["math"]["tickers"], result["math"]["correlation"], highest=False)
    example = "Correlation rescales covariance to sit between -1 and 1. 1 means the holdings moved together. 0 means no straight-line relationship."
    if high:
        example += f" The strongest link in your table is {high[0]} with {high[1]} at {_num(high[2], 2)}."
    if low:
        example += f" The weakest is {low[0]} with {low[1]} at {_num(low[2], 2)}."
    if _has_blank_correlation(result):
        example += " Blank cells are undefined because one holding has zero volatility, so the formula would divide by zero. Cash is the usual cause."
    return {
        "title": "Correlation",
        "parts": [
            ("label", "What it means"),
            (
                "body",
                "Correlation answers 'did these two move together?' without mixing in how large each move was. "
                "Two calm holdings can have a high correlation and still add little risk. "
                "Two wild holdings with a low correlation can still dominate the portfolio.",
            ),
            ("label", "Your example"),
            ("body", example),
            ("label", "What you can conclude"),
            (
                "body",
                "You can say which pairs in this window moved most alike, and which pairs were the more useful diversifiers "
                "on a correlation scale. A pair near 1 did little to offset each other.",
            ),
            ("label", "What you should not conclude"),
            (
                "body",
                "You should not conclude that a low correlation will stay low, or that a blank cell means 'safe' or 'uncorrelated in the market'. "
                "Blank means the statistic is not defined for that pair in this model.",
            ),
        ],
    }


def _component_risk_section(result: dict) -> dict:
    math = result["math"]
    ranked = sorted(
        (
            (ticker, share, component)
            for ticker, share, component in zip(math["tickers"], math["component_share"], math["component_risk"])
            if share is not None
        ),
        key=lambda item: item[1],
        reverse=True,
    )
    if math["zero_risk"]:
        example = (
            "Portfolio volatility is zero, so there is no risk to split. "
            "That happens when the mix is entirely cash or another zero-volatility holding."
        )
        can = "You can say this mix had no estimated swing in the model. The risk chart is empty for that reason."
    elif ranked:
        top = ranked[0]
        weight = dict(zip(math["tickers"], math["weights"])).get(top[0], 0.0)
        example = (
            f"The largest share of portfolio volatility is {top[0]} at {_pct(top[1])} "
            f"({_pct(top[2])} in level terms, against a portfolio volatility of {_pct(math['volatility'])}). "
            "Component risk is weight times (Sigma w), divided by portfolio volatility. "
            "The shares add up to 100% of portfolio volatility. Weight times a holding's own volatility is not used, because those pieces would not add up."
        )
        if top[1] > weight + 0.01:
            comparison = (
                f"more of this mix's past swing ({_pct(top[1])}) than its weight ({_pct(weight)})"
            )
        elif top[1] + 0.01 < weight:
            comparison = (
                f"less of this mix's past swing ({_pct(top[1])}) than its weight ({_pct(weight)})"
            )
        else:
            comparison = f"about the same share of past swing ({_pct(top[1])}) as its weight ({_pct(weight)})"
        can = f"You can say {top[0]} accounts for {comparison}."
    else:
        example = "Component risk could not be split for this mix."
        can = "You can say the split was not available, and stop there."
    if math["negative_component"]:
        example += " One holding has a negative piece, so it reduced portfolio volatility. The chart switches to bars because a pie cannot show a negative slice."
    return {
        "title": "Share of portfolio risk",
        "parts": [
            ("label", "What it means"),
            (
                "body",
                "The risk chart splits portfolio volatility back across holdings. "
                "A slice can be smaller than the holding's weight when that holding diversifies the rest, "
                "and larger when it moves with the rest.",
            ),
            ("label", "Your example"),
            ("body", example),
            ("label", "What you can conclude"),
            ("body", can),
            ("label", "What you should not conclude"),
            (
                "body",
                "You should not conclude that the largest risk slice is a holding to remove. "
                "It may also be the holding that produced the return. The slice is a description of this covariance and these weights.",
            ),
        ],
    }


def _sharpe_section(result: dict) -> dict:
    portfolio = result["portfolio"]
    historical = portfolio["historical_sharpe"]
    objective = portfolio["objective_sharpe"]
    if historical is None:
        example = (
            f"Historical Sharpe is undefined because volatility is {_pct(portfolio['volatility'])}. "
            "Sharpe divides by volatility, so a zero-volatility mix has no Sharpe ratio."
        )
    else:
        example = (
            f"Historical Sharpe is {_ratio(historical)}: "
            f"({_pct(portfolio['historical_return'])} minus your risk-free rate {_pct(result['risk_free_rate'])}) "
            f"divided by volatility {_pct(portfolio['volatility'])}."
        )
    if objective is not None and historical is not None and abs(objective - historical) > 0.01:
        example += (
            f" Objective Sharpe is {_ratio(objective)}. It uses expected return, including any overrides, "
            "so it can differ from the historical figure."
        )
    rows = [row for row in result["comparison"] if row.get("ok") and row.get("objective_sharpe") is not None]
    if rows:
        best = max(rows, key=lambda row: row["objective_sharpe"])
        example += (
            f" Among the named mixes that have a Sharpe ratio, {best['name']} has the highest objective Sharpe "
            f"at {_ratio(best['objective_sharpe'])}."
        )
    return {
        "title": "Sharpe ratio",
        "parts": [
            ("label", "What it means"),
            (
                "body",
                "Sharpe is extra return above the risk-free rate you typed, per unit of volatility. "
                "A higher number is more return per unit of swing on the inputs used. It is not a recommendation.",
            ),
            ("label", "Your example"),
            ("body", example),
            ("label", "What you can conclude"),
            (
                "body",
                "You can rank the mixes on this page by Sharpe, provided you keep the same window and the same risk-free rate. "
                "Changing the risk-free rate changes every Sharpe, even when the prices do not change.",
            ),
            ("label", "What you should not conclude"),
            (
                "body",
                "You should not buy the mix with the higher Sharpe. "
                "The ratio uses a past window, and objective Sharpe will follow an expected return you typed. "
                "An undefined Sharpe is not a score of zero and not an infinite opportunity.",
            ),
        ],
    }


def _drawdown_section(result: dict) -> dict:
    portfolio = result["portfolio"]
    worst = _worst_asset(result["assets"], "max_drawdown", reverse=True)
    return {
        "title": "Maximum drawdown",
        "parts": [
            ("label", "What it means"),
            (
                "body",
                "Maximum drawdown is the largest peak-to-trough fall on the constant-mix path. "
                "It is reported as a positive percentage lost from a peak. "
                "The path pretends you rebalanced back to these weights every day, at no cost.",
            ),
            ("label", "Your example"),
            (
                "body",
                f"The portfolio's largest fall on that path is {_pct(portfolio['max_drawdown'])}. "
                f"Among holdings, {worst['ticker']} had the deepest own-price drawdown at {_pct(worst['max_drawdown'])}. "
                "A holding's own drawdown is not the same as its contribution to the portfolio's drawdown.",
            ),
            ("label", "What you can conclude"),
            (
                "body",
                "You can describe the worst peak-to-trough experience of this rebalanced mix inside the window, "
                "and compare it with the other named mixes if you read their paths the same way.",
            ),
            ("label", "What you should not conclude"),
            (
                "body",
                "You should not treat this percentage as the most you could lose, or as a stop-loss. "
                "A window that did not contain a crash will show a mild drawdown. Costs and a different rebalance rule would change the path.",
            ),
        ],
    }


def _best_worst_section(result: dict) -> dict:
    portfolio = result["portfolio"]
    return {
        "title": "Best and worst month",
        "parts": [
            ("label", "What it means"),
            (
                "body",
                "Daily simple returns are compounded inside each calendar month. "
                "Best month is the highest of those monthly returns. Worst month is the lowest. "
                "They describe the window you selected, not a typical month in general.",
            ),
            ("label", "Your example"),
            (
                "body",
                f"For the portfolio, the best month is {_month(portfolio['best_month'])} "
                f"and the worst month is {_month(portfolio['worst_month'])}.",
            ),
            ("label", "What you can conclude"),
            (
                "body",
                "You can point at the months that helped and hurt this constant-mix path, "
                "and check whether one month is doing most of the work in the historical return.",
            ),
            ("label", "What you should not conclude"),
            (
                "body",
                "You should not expect the next year to contain a month like the best one, "
                "or treat the worst month as a floor. One unusual month can dominate a short window.",
            ),
        ],
    }


def _dividend_section(result: dict) -> dict:
    present = [asset for asset in result["assets"] if asset.get("dividend_yield") is not None]
    missing = [asset["ticker"] for asset in result["assets"] if asset.get("dividend_yield") is None and asset["ticker"] != "CASH"]
    if present:
        shown = ", ".join(f"{asset['ticker']} {_pct(asset['dividend_yield'])}" for asset in present)
        example = f"Yields on file: {shown}."
    else:
        example = "None of the selected holdings has a dividend yield on file."
    if missing:
        example += f" Unavailable, so not invented: {', '.join(missing)}."
    return {
        "title": "Dividend yield",
        "parts": [
            ("label", "What it means"),
            (
                "body",
                "Dividend yield is a separate yearly income figure from the file or the live source. "
                "It is not added into historical return, expected return, or the optimiser. "
                "Price returns on this page can therefore understate what a holder would have received if dividends were reinvested.",
            ),
            ("label", "Your example"),
            ("body", example),
            ("label", "What you can conclude"),
            (
                "body",
                "You can compare the yields that are actually present, and you can notice that the return figures ignore them.",
            ),
            ("label", "What you should not conclude"),
            (
                "body",
                "You should not read 'Unavailable' as a yield of zero. "
                "You should not add the yield on top of an adjusted price that may already include dividends. "
                "Live prices are a best effort and can fold distributions into the price path.",
            ),
        ],
    }


def _strategies_section(spec: dict, result: dict) -> dict:
    sentences = []
    for row in result["comparison"]:
        if not row.get("ok"):
            sentences.append(f"{row['name']}: not available. {row.get('error', '')}")
            continue
        sentences.append(
            f"{row['name']}: volatility {_pct(row['volatility'])}, "
            f"expected return {_pct(row['expected_return'])}, "
            f"objective Sharpe {_ratio(row['objective_sharpe'])}. "
            f"Weights: {_mix(row['weights'])}."
        )
    active = _STRATEGY.get(spec.get("strategy"), "Your weights")
    user = _strategy_row(result, "user")
    if user and not user.get("ok") and spec.get("strategy") != "user":
        sentences.append(
            "Your weights is scored from the weight boxes, and a blank cash lock counts as 0% "
            "even when the cash row still shows a weight chosen by another strategy. "
            "Scaling the remaining weights up to 100% can push one holding through the cap. "
            "That is why this row can be unavailable while the mix in the earlier sections is fine."
        )
    return {
        "title": "The cap and the five mixes",
        "parts": [
            ("label", "What it means"),
            (
                "body",
                "Every mix is long-only: no negative weights, weights sum to 100%, and no holding is above the cap you set. "
                "Your weights scores what you typed, and scales it to 100% only if it did not already sum to 100%. "
                "Equal weight shares the selected holdings. A locked cash weight stays put. "
                "Cautious finds the lowest variance under the cap. "
                "Balanced finds the highest Sharpe using expected returns. "
                "Growth is the same search as Balanced, with cash also capped at 10%. Without cash, Growth matches Balanced.",
            ),
            ("label", "Your example"),
            ("body", f"The figures in the earlier sections use {active}. The five mixes on your cap are:"),
            *[( "body", sentence) for sentence in sentences],
            ("label", "What you can conclude"),
            (
                "body",
                "You can compare these five descriptions under one cap and one window. "
                "If Cautious has the lowest volatility of the three that optimise risk, the solver did the job it was given. "
                "If a cap makes 100% impossible, none of the mixes is meaningful until you raise the cap or add a holding.",
            ),
            ("label", "What you should not conclude"),
            (
                "body",
                "You should not treat the list as a ranking of what to buy. "
                "Balanced and Growth can look very different after one expected-return override, while Cautious will not, "
                "because Cautious does not use expected return. The page is showing that dependence, not hiding it.",
            ),
        ],
    }


def _cash_section(spec: dict, result: dict) -> dict:
    if not result.get("include_cash"):
        return {
            "title": "Cash",
            "parts": [
                ("label", "What it means"),
                (
                    "body",
                    "Cash is an optional synthetic holding. You choose its yearly yield. "
                    "It has no downloaded price, no variance, and no covariance with the other holdings.",
                ),
                ("label", "Your example"),
                ("body", "Cash is switched off, so every weight on the page is in a stock or ETF, and the risk chart has no cash slice."),
                ("label", "What you can conclude"),
                ("body", "You can say this mix's risk comes only from the selected risky holdings."),
                ("label", "What you should not conclude"),
                (
                    "body",
                    "You should not assume the optimiser considered a safe yield. "
                    "Turn cash on if you want Cautious to be allowed to park weight at the yield you type.",
                ),
            ],
        }
    cash = next(asset for asset in result["assets"] if asset["ticker"] == "CASH")
    return {
        "title": "Cash",
        "parts": [
            ("label", "What it means"),
            (
                "body",
                "Cash earns the yield you typed, spread evenly across trading days so that 252 times the daily figure matches that yield. "
                "Because its row in Sigma is zero, it adds weight without adding variance. "
                "That lowers portfolio volatility by taking weight away from the risky holdings. It is not a savings account and not a bond.",
            ),
            ("label", "Your example"),
            (
                "body",
                f"Cash yield {_pct(result['cash_yield'])}, weight {_pct(cash['weight'])}, "
                f"risk share {_pct(cash['component_share']) if cash['component_share'] is not None else 'none'}. "
                "Every cash day earns the same amount, so its own best and worst months differ only because months have different numbers of trading days. "
                "A blank cash lock is scored as 0% when the strategy is Your weights. "
                "Growth will not put more than 10% in cash even if the per-holding cap is higher.",
            ),
            ("label", "What you can conclude"),
            (
                "body",
                "You can say how much of the calmer volatility came from moving weight into a zero-risk sleeve, "
                "rather than from a smarter mix of the risky holdings. Compare Cautious with cash against the same names without cash if you want that split to be obvious.",
            ),
            ("label", "What you should not conclude"),
            (
                "body",
                "You should not conclude that cash is riskless in life. "
                "Inflation, a bank limit, and a yield that changes are outside this model. "
                "A zero risk slice means the model assigned no variance, not that the pounds or dollars cannot lose purchasing power.",
            ),
        ],
    }


def _frontier_section(result: dict) -> dict:
    points = result["charts"]["frontier"]
    if len(points) >= 2:
        left = min(points, key=lambda point: point["volatility"])
        example = (
            f"The curve has {len(points)} points. The lowest volatility on it is {_pct(left['volatility'])} "
            f"at an expected return of {_pct(left['expected_return'])}. "
            "Each point is the lowest-volatility mix that hits that expected return, under the same cap."
        )
        gap = abs(left["volatility"] - result["portfolio"]["volatility"])
        if spec_is_cautious(result) and gap < 0.002:
            example += (
                " That lines up with the Cautious mix on this page. "
                "A hundredth of a percentage point can come from the curve using a coarser search than Cautious does."
            )
    elif len(points) == 1:
        example = "Only one frontier point was available, so the holdings do not offer a range of expected returns under this cap."
    else:
        example = "The frontier could not be drawn for these inputs."
    return {
        "title": "The frontier",
        "parts": [
            ("label", "What it means"),
            (
                "body",
                "The frontier plots expected return against volatility for mixes that minimise variance at each target return. "
                "Named strategies are marked on the same axes. Equal weight and Your weights can sit inside the curve. "
                "Growth can also sit inside it, because Growth adds a 10% cash cap that the drawn curve does not use.",
            ),
            ("label", "Your example"),
            ("body", example),
            ("label", "What you can conclude"),
            (
                "body",
                "You can see whether your chosen mix is near the lowest-volatility mixes for its expected return, "
                "or whether it takes more volatility than another mix with a similar expected return on this window.",
            ),
            ("label", "What you should not conclude"),
            (
                "body",
                "You should not treat the curve as the set of future opportunities. "
                "It is redrawn from this covariance and these expected returns. Change the window or an override, and the curve moves.",
            ),
        ],
    }


def _holdings_section(result: dict) -> dict:
    parts = [
        ("label", "How to read a row"),
        (
            "body",
            "Each note uses the weight in the active mix, the holding's own history, and its share of portfolio volatility. "
            "Own volatility is not the same as risk share. A holding can be wild on its own and still be a small slice of portfolio risk if its weight is small or it diversifies the rest.",
        ),
    ]
    for asset in result["assets"]:
        share = _pct(asset["component_share"]) if asset["component_share"] is not None else "not defined"
        parts.append(("label", f"{asset['ticker']} - {asset['name']}"))
        if asset["ticker"] == "CASH":
            parts.append(
                (
                    "body",
                    f"Weight {_pct(asset['weight'])}. The model pays the yield you typed, {_pct(asset['expected_return'])} a year, "
                    f"in equal daily amounts, so own volatility is {_pct(asset['volatility'])} and the share of portfolio volatility is {share}. "
                    "You can treat this row as a zero-variance sleeve. "
                    "You should not treat the yield as a forecast of a bank rate, or as protection against inflation.",
                )
            )
            continue
        dividend = (
            f"Dividend yield on file {_pct(asset['dividend_yield'])}."
            if asset.get("dividend_yield") is not None
            else "Dividend yield unavailable, so it is left out rather than set to zero."
        )
        parts.append(
            (
                "body",
                f"Weight {_pct(asset['weight'])}. Historical return {_pct(asset['historical_return'])}. "
                f"Expected return used {_pct(asset['expected_return'])}. Own volatility {_pct(asset['volatility'])}. "
                f"Own Sharpe {_ratio(asset['sharpe'])}. Own max drawdown {_pct(asset['max_drawdown'])}. "
                f"Best month {_month(asset['best_month'])}. Worst month {_month(asset['worst_month'])}. "
                f"Share of portfolio volatility {share}. {dividend} "
                f"You can describe {asset['ticker']} on those terms for this window. "
                f"You should not promote it, or drop it, on this paragraph alone.",
            )
        )
    return {"title": "Each holding in this mix", "parts": parts}


def _conclusion_section(result: dict) -> dict:
    portfolio = result["portfolio"]
    return {
        "title": "A conclusion this page can support",
        "parts": [
            ("label", "A sentence that stays inside the evidence"),
            (
                "body",
                f"On this window, these weights had historical return {_pct(portfolio['historical_return'])}, "
                f"volatility {_pct(portfolio['volatility'])}, historical Sharpe {_ratio(portfolio['historical_sharpe'])}, "
                f"and a peak-to-trough fall of {_pct(portfolio['max_drawdown'])} on a constant-mix path. "
                "The other named mixes on the screen are the relevant comparisons, because they use the same prices, the same cap, and the same risk-free rate.",
            ),
            ("label", "A sentence that leaves the evidence"),
            (
                "body",
                "Any sentence that says what will happen next, what you ought to buy, or that one holding is safe because its risk slice is small. "
                "The guide is finished when you can tell those two kinds of sentence apart on your own numbers.",
            ),
        ],
    }


def _override_sentence(result: dict, ticker: str, value: float) -> str:
    asset = next((item for item in result["assets"] if item["ticker"] == ticker), None)
    if asset is None:
        return f"{ticker} was overridden."
    return (
        f"{ticker}'s historical average is {_pct(asset['historical_return'])}; "
        f"the expected return used instead is {_pct(value)}."
    )


def _weight_sentence(result: dict) -> str:
    return ", ".join(
        f"{ticker} {_pct(weight)}" for ticker, weight in zip(result["math"]["tickers"], result["math"]["weights"])
    )


def _mix(weights: list[dict]) -> str:
    return ", ".join(f"{item['ticker']} {_pct(item['weight'])}" for item in weights)


def _strategy_row(result: dict, key: str) -> dict | None:
    return next((row for row in result["comparison"] if row["key"] == key), None)


def _best_asset(assets: list[dict], field: str) -> dict:
    return max(assets, key=lambda asset: asset[field] if asset[field] is not None else float("-inf"))


def _worst_asset(assets: list[dict], field: str, reverse: bool = False) -> dict:
    if reverse:
        return max(assets, key=lambda asset: asset[field] if asset[field] is not None else float("-inf"))
    return min(assets, key=lambda asset: asset[field] if asset[field] is not None else float("inf"))


def _extreme_pair(tickers: list[str], matrix: list[list], highest: bool) -> tuple[str, str, float] | None:
    found = None
    for i, left in enumerate(tickers):
        for j in range(i + 1, len(tickers)):
            value = matrix[i][j]
            if value is None:
                continue
            if found is None:
                found = (left, tickers[j], value)
                continue
            if highest and value > found[2]:
                found = (left, tickers[j], value)
            if not highest and value < found[2]:
                found = (left, tickers[j], value)
    return found


def _has_blank_correlation(result: dict) -> bool:
    return any(value is None for row in result["math"]["correlation"] for value in row)


def _window_label(window: str) -> str:
    return {"1y": "1 year", "3y": "3 years", "5y": "5 years", "all": "all available prices"}.get(window, window)


def spec_is_cautious(result: dict) -> bool:
    row = _strategy_row(result, "min_variance")
    portfolio = result["portfolio"]
    return bool(row and row.get("ok") and abs(row["volatility"] - portfolio["volatility"]) < 1e-9)


def _pct(value, digits: int = 2) -> str:
    if value is None:
        return "unavailable"
    number = float(value)
    if abs(number) < 5e-5:
        number = 0.0
    return f"{number * 100:.{digits}f}%"


def _num(value, digits: int = 4) -> str:
    if value is None:
        return "unavailable"
    return f"{float(value):.{digits}f}"


def _ratio(value) -> str:
    if value is None:
        return "undefined"
    return f"{float(value):.2f}"


def _month(entry) -> str:
    if not entry:
        return "unavailable"
    return f"{entry['label']} ({_pct(entry['return'])})"


def _latin(text: str) -> str:
    cleaned = (
        text.replace("\u2014", " - ")
        .replace("\u2013", "-")
        .replace("\u2212", "-")
        .replace("\u00d7", "x")
        .replace("\u2019", "'")
        .replace("\u2018", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
    )
    return cleaned.encode("latin-1", "replace").decode("latin-1")


def _title_block(pdf: FPDF, document: dict) -> None:
    pdf.set_fill_color(227, 241, 235)
    pdf.set_text_color(26, 95, 74)
    pdf.set_font("Helvetica", "B", 18)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(0, 10, _latin("Portfolio Lab"), fill=True)
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(0, 8, _latin(f"Explained guide: {document['name']}"), fill=True)
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(28, 36, 33)
    stamped = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(0, 6, _latin(f"Built from the inputs on screen. {stamped}."), fill=True)
    pdf.ln(3)
    pdf.set_font("Helvetica", "I", 10)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(0, 5.5, _latin(document["disclaimer"]))
    pdf.ln(2)
    pdf.set_font("Helvetica", "", 11)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(0, 6, _latin(document["intro"]))
    pdf.ln(2)


def _heading(pdf: FPDF, text: str) -> None:
    if pdf.get_y() > 250:
        pdf.add_page()
    pdf.ln(2)
    pdf.set_text_color(26, 95, 74)
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(0, 7, _latin(text))
    pdf.set_text_color(28, 36, 33)
    pdf.ln(1)


def _label(pdf: FPDF, text: str) -> None:
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(0, 6, _latin(text))


def _body(pdf: FPDF, text: str) -> None:
    pdf.set_font("Helvetica", "", 11)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(0, 5.6, _latin(text))
    pdf.ln(1.2)
