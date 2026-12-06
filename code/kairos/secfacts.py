"""The SEC company-facts tags Kairos uses, and how one companyfacts JSON becomes rows (shared by the research build
scripts/build_fundamentals.py and the live paper-trading job)."""
import pandas as pd

TAGS = {  # (taxonomy, tag): what it is
    ("us-gaap", "NetIncomeLoss"): "net income", ("us-gaap", "Revenues"): "revenue",
    ("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax"): "revenue", ("us-gaap", "SalesRevenueNet"): "revenue",
    ("us-gaap", "RevenueFromContractWithCustomerIncludingAssessedTax"): "revenue", ("us-gaap", "GrossProfit"): "gross profit",
    ("us-gaap", "OperatingIncomeLoss"): "operating income", ("us-gaap", "NetCashProvidedByUsedInOperatingActivities"): "operating cash flow",
    ("us-gaap", "Assets"): "assets", ("us-gaap", "Liabilities"): "liabilities", ("us-gaap", "StockholdersEquity"): "equity",
    ("us-gaap", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"): "equity incl. minority",
    ("us-gaap", "EarningsPerShareDiluted"): "diluted EPS", ("us-gaap", "WeightedAverageNumberOfDilutedSharesOutstanding"): "diluted shares",
    ("dei", "EntityCommonStockSharesOutstanding"): "shares outstanding (cover page)", ("us-gaap", "CommonStockSharesOutstanding"): "shares outstanding",
    ("us-gaap", "PaymentsOfDividends"): "dividends paid", ("us-gaap", "PaymentsForRepurchaseOfCommonStock"): "buybacks",
}

COLS = ["cik", "tax", "tag", "unit", "val", "start", "end", "fy", "fp", "form", "filed", "accn", "frame"]


def rows(j):
    """companyfacts JSON -> list of tuples in COLS order, for the TAGS we use."""
    out = []
    for (tax, tag) in TAGS:
        for unit, vals in j.get("facts", {}).get(tax, {}).get(tag, {}).get("units", {}).items():
            for v in vals:
                out.append((int(j["cik"]), tax, tag, unit, v.get("val"), v.get("start"), v.get("end"), v.get("fy"), v.get("fp"),
                            v.get("form"), v.get("filed"), v.get("accn"), v.get("frame")))
    return out


def table(rs):
    facts = pd.DataFrame(rs, columns=COLS)
    for c in ("start", "end", "filed"):
        facts[c] = pd.to_datetime(facts[c])
    return facts
