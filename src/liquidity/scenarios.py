"""Stress scenarios, applied identically to every bank.

The 30-day scenarios raise the LCR's own run-off rates. The 7-day
scenario follows the direction of the PRA's 2026 consultation on
liquidity (CP5/26), which asks firms to test outflows that peak in the
first days of a stress. Its rates are my own judgement, set with
reference to the runs of March 2023: Silicon Valley Bank UK lost about
30% of its deposits in a day and Credit Suisse about 25% in a week.
Those were largely uninsured corporate and wealth deposits, so the rates
below for insured retail savings are much lower.

Fixed-term and notice deposits that cannot leave within 30 days are held
at the banks' own treatment. Collateral, pipeline and other contractual
items stay at their LCR amounts, pro-rated for the 7-day case.
"""
from .model import Scenario

NAME_SPECIFIC = Scenario(
    "Name-specific run, 30 days",
    "Bad news about one bank: savers on easy access leave and wholesale depositors do not roll.",
    rates={"retail_stable": 0.10, "retail_less_stable": 0.25,
           "wholesale_operational": 0.50, "wholesale_non_operational": 1.00},
    inflow_haircut=0.25,
)
MARKET_WIDE = Scenario(
    "Market-wide stress, 30 days",
    "A system-wide squeeze: milder deposit loss, but borrowers pay late and wholesale markets thin out.",
    rates={"retail_stable": 0.05, "retail_less_stable": 0.15, "wholesale_non_operational": 0.75},
    inflow_haircut=0.50,
)
ACUTE_7_DAY = Scenario(
    "Acute run, 7 days",
    "A fast digital run in the first week, measured against the buffer alone.",
    rates={"retail_stable": 0.05, "retail_less_stable": 0.15,
           "wholesale_operational": 0.25, "wholesale_non_operational": 0.50},
    inflow_haircut=0.50, horizon_days=7,
)
THIRTY_DAY = [NAME_SPECIFIC, MARKET_WIDE]
ALL = [NAME_SPECIFIC, MARKET_WIDE, ACUTE_7_DAY]
