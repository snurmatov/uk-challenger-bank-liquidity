"""Liquidity coverage ratio (LCR) rebuilt from each bank's published UK LIQ1 table.

LCR = high-quality liquid assets (HQLA) / net cash outflows over 30 days.
Net outflows = outflows - min(inflows, 75% of outflows).

Each LIQ1 line has an unweighted balance and a weighted amount; their
ratio is the run-off rate the bank applied under the PRA's LCR rules.

Two cautions shape everything below.

1. LIQ1 reports 12-month averages, and the published LCR is the average
   of twelve monthly ratios. A ratio rebuilt from the averaged lines is a
   ratio of averages, so it will not equal the published figure exactly.
2. "Stable" and "less stable" are regulatory classes (LCR Articles 24 and
   25). A deposit is stable only if it is covered by the FSCS and also
   sits in an established relationship or a transactional account. A
   savings bank can therefore have well-insured deposits that are still
   classed as less stable.
"""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

RETAIL_ON_DEMAND = ["retail_stable", "retail_less_stable"]
RETAIL_LINES = RETAIL_ON_DEMAND + ["retail_exempt_and_other"]
OUTFLOW_LINES = RETAIL_LINES + ["wholesale_operational", "wholesale_non_operational", "unsecured_debt",
                                "secured_wholesale", "derivatives_collateral", "credit_liquidity_facilities",
                                "other_contractual", "other_contingent"]
INFLOW_LINES = ["inflows_performing", "inflows_other"]
INFLOW_CAP = 0.75


def load(path) -> dict:
    df = pd.read_csv(path)
    return {b: g.set_index("line")[["unweighted", "weighted"]] for b, g in df.groupby("bank", sort=False)}


def lcr(table: pd.DataFrame) -> dict:
    out = table.loc[OUTFLOW_LINES, "weighted"].sum()
    inflow = min(table.loc[INFLOW_LINES, "weighted"].sum(), INFLOW_CAP * out)
    hqla = table.loc["hqla", "weighted"]
    return {"hqla": hqla, "outflows": out, "inflows": inflow, "net_outflows": out - inflow,
            "lcr": hqla / (out - inflow), "surplus": hqla - (out - inflow)}


def run_off_rates(table: pd.DataFrame) -> pd.Series:
    """Rate the bank applied to each line: weighted amount / unweighted balance."""
    t = table.loc[OUTFLOW_LINES + INFLOW_LINES]
    return (t.weighted / t.unweighted.where(t.unweighted > 0)).rename("rate")


@dataclass
class Scenario:
    name: str
    description: str
    # Run-off rate floors by line: the stressed rate is the higher of this and the bank's own rate.
    rates: dict = field(default_factory=dict)
    inflow_haircut: float = 0.0     # share of LCR inflows that fail to arrive
    hqla_haircut: float = 0.0       # mark-down on the buffer when it is sold or repoed
    horizon_days: int = 30          # flows that are not run-off driven are scaled to this horizon


def apply(table: pd.DataFrame, s: Scenario) -> pd.DataFrame:
    t = table.copy()
    scale = s.horizon_days / 30
    # Contractual and look-back items (collateral, pipeline, inflows) are pro-rated to the horizon.
    for line in OUTFLOW_LINES + INFLOW_LINES:
        if line not in s.rates:
            t.loc[line, "weighted"] *= scale
    for line, rate in s.rates.items():
        own = t.loc[line, "weighted"] if s.horizon_days == 30 else 0.0
        t.loc[line, "weighted"] = max(own, rate * t.loc[line, "unweighted"])
    t.loc[INFLOW_LINES, "weighted"] *= 1 - s.inflow_haircut
    t.loc["hqla", "weighted"] *= 1 - s.hqla_haircut
    return t


def reverse_stress(table: pd.DataFrame, extra_capacity: float = 0.0) -> float:
    """Share of on-demand retail deposits that must leave in 30 days to exhaust the buffer.

    All other flows stay at their LCR weights and the banks' own retail run-off
    assumptions are replaced, not added to, so a bank is not penalised twice for
    classifying its deposits conservatively. `extra_capacity` adds borrowing
    capacity at the Bank of England where a bank discloses it.
    """
    other_out = table.loc[[l for l in OUTFLOW_LINES if l not in RETAIL_ON_DEMAND], "weighted"].sum()
    inflow = table.loc[INFLOW_LINES, "weighted"].sum()
    on_demand = table.loc[RETAIL_ON_DEMAND, "unweighted"].sum()
    return (table.loc["hqla", "weighted"] + extra_capacity - other_out + inflow) / on_demand


def sensitivity_grid(table: pd.DataFrame, less_stable_rates, hqla_haircuts) -> pd.DataFrame:
    """Stressed LCR for each pair of less-stable run-off rate and buffer haircut."""
    grid = pd.DataFrame(index=[f"{h:.0%}" for h in hqla_haircuts], columns=[f"{r:.0%}" for r in less_stable_rates], dtype=float)
    for h in hqla_haircuts:
        for r in less_stable_rates:
            s = Scenario("grid", "", rates={"retail_less_stable": r}, hqla_haircut=h)
            grid.loc[f"{h:.0%}", f"{r:.0%}"] = lcr(apply(table, s))["lcr"]
    return grid
