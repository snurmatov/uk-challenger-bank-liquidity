import pandas as pd
import pytest

from src.liquidity.model import (load, lcr, run_off_rates, apply, reverse_stress, sensitivity_grid,
                                 Scenario, OUTFLOW_LINES, INFLOW_LINES, RETAIL_ON_DEMAND)
from src.liquidity.scenarios import ALL, NAME_SPECIFIC, MARKET_WIDE, ACUTE_7_DAY
import run_analysis

BANKS = load("data/liq1_disclosures.csv")
PUB = pd.read_csv("data/published_ratios.csv").set_index("bank")


@pytest.mark.parametrize("bank", list(BANKS))
def test_entered_lines_add_to_published_totals(bank):
    t = BANKS[bank]
    assert t.loc[OUTFLOW_LINES, "weighted"].sum() == pytest.approx(PUB.loc[bank, "total_outflows"], abs=1.0)
    assert t.loc[INFLOW_LINES, "weighted"].sum() == pytest.approx(PUB.loc[bank, "total_inflows"], abs=1.0)
    assert lcr(t)["net_outflows"] == pytest.approx(PUB.loc[bank, "net_outflows"], abs=1.0)


@pytest.mark.parametrize("bank", list(BANKS))
def test_ratio_of_averages_is_close_to_but_not_forced_onto_published_lcr(bank):
    # The published LCR averages twelve monthly ratios, so a gap of up to about 2 points is expected.
    assert lcr(BANKS[bank])["lcr"] == pytest.approx(PUB.loc[bank, "lcr"], abs=0.025)


def test_stable_retail_deposits_run_off_at_five_percent_and_less_stable_above_ten():
    for bank, t in BANKS.items():
        r = run_off_rates(t)
        assert r["retail_stable"] == pytest.approx(0.05, abs=0.001), bank
        assert 0.10 < r["retail_less_stable"] < 0.20, bank


def table(hqla=100.0, less_stable=(1000.0, 100.0), stable=(0.0, 0.0), inflow=0.0, pipeline=0.0):
    rows = {l: (0.0, 0.0) for l in OUTFLOW_LINES + INFLOW_LINES}
    rows["retail_less_stable"], rows["retail_stable"] = less_stable, stable
    rows["other_contingent"] = (pipeline, pipeline)
    rows["inflows_other"] = (inflow, inflow)
    rows["hqla"] = (None, hqla)
    return pd.DataFrame(rows, index=["unweighted", "weighted"]).T


def test_inflows_are_capped_at_75_percent_of_outflows():
    m = lcr(table(hqla=50, inflow=90))
    assert m["inflows"] == 75 and m["net_outflows"] == 25 and m["lcr"] == 2.0


def test_stress_never_lowers_a_30_day_outflow():
    t = table(hqla=200, inflow=40)
    low = Scenario("x", "", rates={"retail_less_stable": 0.05}, inflow_haircut=0.5, hqla_haircut=0.1)
    st = apply(t, low)
    assert st.loc["retail_less_stable", "weighted"] == 100     # the bank's own 10% beats a 5% floor
    assert st.loc["inflows_other", "weighted"] == 20 and st.loc["hqla", "weighted"] == 180
    assert apply(t, Scenario("y", "", rates={"retail_less_stable": 0.25})).loc["retail_less_stable", "weighted"] == 250


def test_seven_day_scenario_pro_rates_contractual_items():
    t = table(hqla=500, pipeline=300, inflow=60)
    s = Scenario("acute", "", rates={"retail_less_stable": 0.15}, horizon_days=7)
    st = apply(t, s)
    assert st.loc["retail_less_stable", "weighted"] == 150
    assert st.loc["other_contingent", "weighted"] == pytest.approx(70)     # 300 x 7/30
    assert st.loc["inflows_other", "weighted"] == pytest.approx(14)


def test_reverse_stress_replaces_the_banks_own_retail_assumption():
    # HQLA 300, no other flows: 30% of 1,000 on-demand deposits must leave, whatever the bank's own rate.
    assert reverse_stress(table(hqla=300, less_stable=(1000.0, 100.0))) == pytest.approx(0.30)
    assert reverse_stress(table(hqla=300, less_stable=(1000.0, 200.0))) == pytest.approx(0.30)
    assert reverse_stress(table(hqla=300), extra_capacity=200) == pytest.approx(0.50)
    # The run found must take the LCR to exactly 100%.
    for bank, t in BANKS.items():
        r = reverse_stress(t)
        st = t.copy()
        st.loc[RETAIL_ON_DEMAND, "weighted"] = r * st.loc[RETAIL_ON_DEMAND, "unweighted"]
        assert lcr(st)["lcr"] == pytest.approx(1.0), bank


def test_sensitivity_grid_falls_with_run_off_and_haircut():
    g = sensitivity_grid(BANKS["Paragon Bank"], [0.10, 0.25, 0.40], [0.0, 0.10])
    assert g.iloc[0].is_monotonic_decreasing and (g.iloc[1] < g.iloc[0]).all()


def test_end_to_end(capsys):
    banks, recon, mix, stress, rev, nsfr, rates, grids = run_analysis.main()
    capsys.readouterr()
    assert recon.lines_minus_published.abs().max() < 1
    assert mix.less_stable_share_of_on_demand.idxmax() == "Paragon Bank"
    assert stress[NAME_SPECIFIC.name].idxmin() == "Paragon Bank"       # weakest on the LCR-floor stress...
    assert rev.run_to_exhaust_buffer.idxmin() == "OSB Group"            # ...but not on the reverse stress test
    assert (stress[MARKET_WIDE.name] > stress[NAME_SPECIFIC.name]).all()
    assert (nsfr.asf_over_rsf - nsfr.nsfr_published).abs().max() < 0.005
