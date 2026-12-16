"""Compare the liquidity of three UK challenger banks from their Pillar 3 disclosures.

1. Rebuild each LCR from the published LIQ1 lines; check the lines add to the
   published totals and show the gap to the published ratio.
2. Read off the run-off rates each bank applies and the make-up of its deposits.
3. Apply two 30-day stress scenarios and a 7-day acute run on identical terms.
4. Reverse stress test: the retail run that exhausts the buffer, with and
   without disclosed Bank of England capacity.
5. Sensitivity grid: less-stable run-off rate against a haircut on the buffer.
6. Latest published ratios and NSFR. Write an Excel pack and charts.
"""
from pathlib import Path
import json

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.liquidity.model import (load, lcr, run_off_rates, apply, reverse_stress, sensitivity_grid,
                                 OUTFLOW_LINES, INFLOW_LINES, RETAIL_ON_DEMAND, RETAIL_LINES)
from src.liquidity.scenarios import ALL, THIRTY_DAY, ACUTE_7_DAY, NAME_SPECIFIC

ROOT = Path(__file__).parent
DATA, OUT = ROOT / "data", ROOT / "output"
NICE = {"retail_stable": "Retail deposits, stable (Art. 24)", "retail_less_stable": "Retail deposits, less stable (Art. 25)",
        "retail_exempt_and_other": "Retail term and notice deposits exempt under Art. 25(4), plus residual",
        "wholesale_operational": "Wholesale, operational", "wholesale_non_operational": "Wholesale, non-operational",
        "unsecured_debt": "Unsecured debt", "secured_wholesale": "Secured wholesale funding",
        "derivatives_collateral": "Derivatives and collateral", "credit_liquidity_facilities": "Credit and liquidity facilities",
        "other_contractual": "Other contractual obligations", "other_contingent": "Other contingent obligations",
        "inflows_performing": "Inflows from performing loans", "inflows_other": "Other inflows"}
RATES = [0.10, 0.15, 0.20, 0.25, 0.30, 0.40]
HAIRCUTS = [0.0, 0.05, 0.10, 0.15]


def main():
    banks = load(DATA / "liq1_disclosures.csv")
    pub = pd.read_csv(DATA / "published_ratios.csv").set_index("bank")
    boe = pd.read_csv(DATA / "boe_capacity.csv").set_index("bank")
    latest = pd.read_csv(DATA / "latest_key_metrics.csv")

    recon, rates, mix, stress, rev, nsfr, grids = [], {}, [], [], [], [], {}
    for b, t in banks.items():
        m = lcr(t)
        recon.append({"bank": b, "entity": pub.loc[b, "entity"], "period": pub.loc[b, "period"],
                      "outflow_lines_sum": m["outflows"], "outflows_published": pub.loc[b, "total_outflows"],
                      "lines_minus_published": m["outflows"] - pub.loc[b, "total_outflows"],
                      "net_outflows_published": pub.loc[b, "net_outflows"], "hqla": m["hqla"],
                      "lcr_ratio_of_averages": m["hqla"] / pub.loc[b, "net_outflows"],
                      "lcr_published_average_of_ratios": pub.loc[b, "lcr"],
                      "gap_pts": (m["hqla"] / pub.loc[b, "net_outflows"] - pub.loc[b, "lcr"]) * 100})
        rates[b] = run_off_rates(t)
        u = t.unweighted
        retail, on_demand = u[RETAIL_LINES].sum(), u[RETAIL_ON_DEMAND].sum()
        mix.append({"bank": b, "retail_deposits": retail, "on_demand_retail": on_demand,
                    "stable_share_of_retail": u.retail_stable / retail,
                    "less_stable_share_of_retail": u.retail_less_stable / retail,
                    "exempt_share_of_retail": u.retail_exempt_and_other / retail,
                    "less_stable_share_of_on_demand": u.retail_less_stable / on_demand,
                    "hqla_to_retail": m["hqla"] / retail,
                    "wholesale_share_of_outflows": t.weighted[["wholesale_operational", "wholesale_non_operational"]].sum() / m["outflows"]})
        row = {"bank": b, "LCR from published lines": m["lcr"]}
        for s in THIRTY_DAY:
            row[s.name] = lcr(apply(t, s))["lcr"]
        a = lcr(apply(t, ACUTE_7_DAY))
        row["7-day net outflow"] = a["net_outflows"]
        row["7-day outflow as share of buffer"] = a["net_outflows"] / a["hqla"]
        stress.append(row)
        capacity = boe.loc[b, "counted_as_capacity"]
        rev.append({"bank": b, "run_to_exhaust_buffer": reverse_stress(t),
                    "boe_capacity_counted": capacity,
                    "run_to_exhaust_buffer_and_boe": reverse_stress(t, capacity) if pd.notna(capacity) else np.nan,
                    "boe_note": boe.loc[b, "note"]})
        nsfr.append({"bank": b, "asf": pub.loc[b, "asf"], "rsf": pub.loc[b, "rsf"], "nsfr_published": pub.loc[b, "nsfr"],
                     "asf_over_rsf": pub.loc[b, "asf"] / pub.loc[b, "rsf"], "headroom": pub.loc[b, "asf"] - pub.loc[b, "rsf"]})
        grids[b] = sensitivity_grid(t, RATES, HAIRCUTS)
    recon, mix, stress, rev, nsfr = (pd.DataFrame(x).set_index("bank") for x in (recon, mix, stress, rev, nsfr))
    rates = pd.DataFrame(rates).rename(index=NICE)

    # Controls: the entered lines must add to each bank's published outflow total (within GBP 1m).
    assert recon.lines_minus_published.abs().max() < 1.0, recon.lines_minus_published

    # Where does the name-specific stress come from? Extra outflow by line, as a share of HQLA.
    drivers = {}
    for b, t in banks.items():
        st = apply(t, NAME_SPECIFIC)
        d = st.loc[OUTFLOW_LINES, "weighted"] - t.loc[OUTFLOW_LINES, "weighted"]
        d["inflows lost"] = t.loc[INFLOW_LINES, "weighted"].sum() - st.loc[INFLOW_LINES, "weighted"].sum()
        drivers[b] = d / t.loc["hqla", "weighted"]
    drivers = pd.DataFrame(drivers).rename(index=NICE)
    drivers = drivers[(drivers.abs() > 1e-9).any(axis=1)]

    OUT.mkdir(exist_ok=True)
    headline = {k: v.reset_index().to_dict("records") for k, v in
                {"recon": recon, "mix": mix, "stress": stress, "reverse": rev, "nsfr": nsfr}.items()}
    headline["latest"] = latest.to_dict("records")
    headline["rates"] = {b: {k: (None if pd.isna(v) else float(v)) for k, v in run_off_rates(t).items()} for b, t in banks.items()}
    (OUT / "headline.json").write_text(json.dumps(headline, indent=2, default=lambda o: None if pd.isna(o) else float(o)))

    sheets = [("LCR_reconciliation", recon), ("Run_off_rates", rates), ("Deposit_mix", mix), ("Stress", stress),
              ("Stress_drivers", drivers), ("Reverse_stress", rev), ("NSFR", nsfr),
              ("Latest_key_metrics", latest.set_index("bank"))]
    sheets += [(f"Grid_{b.split()[0]}", g) for b, g in grids.items()]
    sheets += [("Scenarios", pd.DataFrame([{"scenario": s.name, "description": s.description, "horizon_days": s.horizon_days,
                                            "run_off_floors": str(s.rates), "inflows_lost": s.inflow_haircut} for s in ALL]).set_index("scenario")),
               ("Sources", pub[["entity", "period", "basis", "source"]]), ("BoE_capacity", boe)]
    money = ("sum", "published", "hqla", "deposits", "retail", "outflow", "asf", "rsf", "headroom", "capacity", "gbp")
    with pd.ExcelWriter(OUT / "challenger_bank_liquidity.xlsx", engine="openpyxl") as xw:
        for name, df in sheets:
            df.to_excel(xw, sheet_name=name)
            ws = xw.sheets[name]
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = min(max(12, max(len(str(c.value or "")) for c in col) + 2), 70)
                head = str(col[0].value or "").lower()
                for c in col[1:]:
                    if isinstance(c.value, (int, float)) and not isinstance(c.value, bool):
                        if name.startswith("Grid") or name in ("Run_off_rates", "Stress_drivers"):
                            c.number_format = "0.0%"
                        elif "pts" in head or "days" in head:
                            c.number_format = "0.0"
                        elif any(k in head for k in ("lcr", "nsfr", "share", "run_to", "30 days", "to_retail", "over_rsf", "inflows_lost")) and "published_average" not in head or "lcr_published" in head:
                            c.number_format = "0.0%"
                        elif any(k in head for k in money) or "7-day net" in head:
                            c.number_format = "#,##0.0"
            ws.freeze_panes = "B2"

    charts(mix, stress, rev, grids, latest)
    pd.set_option("display.width", 250)
    for df in (recon.drop(columns="entity").round(3), mix.round(3), stress.round(3), rev.drop(columns="boe_note").round(3), nsfr.round(3), rates.round(3), drivers.round(3)):
        print(df.to_string(), "\n")
    return banks, recon, mix, stress, rev, nsfr, rates, grids


def charts(mix, stress, rev, grids, latest):
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.grid": True, "axes.grid.axis": "y", "grid.color": "#e6e9ed", "axes.axisbelow": True})
    navy, teal, grey, red, sand = "#1f3a5f", "#2a9d8f", "#9aa5b1", "#c8553d", "#e9c46a"
    pct = lambda v, _: f"{v:.0%}"
    banks = list(stress.index)

    def finish(fig, ax, title, name, ncol=3):
        fig.suptitle(title, x=0.01, ha="left", weight="bold", fontsize=11.5)
        ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=ncol, borderaxespad=0.2)
        fig.tight_layout(rect=(0, 0, 1, 0.97)); fig.savefig(OUT / name, dpi=170); plt.close(fig)

    cols = ["LCR from published lines", "Market-wide stress, 30 days", "Name-specific run, 30 days"]
    fig, ax = plt.subplots(figsize=(7.6, 4.1))
    x = np.arange(len(banks)); w = 0.26
    for i, (c, color) in enumerate(zip(cols, [grey, sand, navy])):
        vals = stress[c].to_numpy()
        ax.bar(x + (i - 1) * w, vals, w * 0.92, color=color, label=c)
        for xi, v in zip(x, vals):
            ax.text(xi + (i - 1) * w, v + 0.045, f"{v:.0%}", ha="center", fontsize=9, weight="bold" if i == 2 else None,
                    zorder=5, bbox=dict(facecolor="white", edgecolor="none", pad=0.6))
    ax.axhline(1.0, color=red, lw=1.2, ls="--", zorder=1); ax.set_xlim(-0.55, len(banks) - 0.05)
    ax.text(len(banks) - 0.08, 1.03, "100%\nminimum", color=red, fontsize=8.5, ha="right", va="bottom")
    ax.set_xticks(x, banks); ax.yaxis.set_major_formatter(pct); ax.set_ylabel("Liquidity coverage ratio")
    ax.set_ylim(0, stress[cols].to_numpy().max() * 1.12)
    finish(fig, ax, "LCR under two 30-day stress scenarios", "chart_lcr_stress.png", ncol=1)

    fig, ax = plt.subplots(figsize=(7.6, 3.6))
    left = np.zeros(len(banks))
    for c, color, lab in [("stable_share_of_retail", navy, "Stable: insured and in an established relationship (5% run-off)"),
                          ("less_stable_share_of_retail", red, "Less stable: other on-demand deposits (10% to 20%)"),
                          ("exempt_share_of_retail", grey, "Term and notice deposits that cannot leave within 30 days")]:
        v = mix[c].to_numpy()
        ax.barh(banks, v, left=left, color=color, label=lab, height=0.55)
        for yi, (l, val) in enumerate(zip(left, v)):
            if val > 0.06:
                ax.text(l + val / 2, yi, f"{val:.0%}", ha="center", va="center", color="white", weight="bold", fontsize=9.5)
        left += v
    ax.xaxis.set_major_formatter(pct); ax.set_xlim(0, 1); ax.grid(False); ax.invert_yaxis(); ax.set_xlabel("Share of retail deposits")
    finish(fig, ax, "How each bank's retail deposits are classified", "chart_deposit_mix.png", ncol=1)

    fig, ax = plt.subplots(figsize=(7.6, 4))
    a, bcap = rev.run_to_exhaust_buffer.to_numpy(), rev.run_to_exhaust_buffer_and_boe.to_numpy()
    ax.bar(x - 0.2, a, 0.38, color=navy, label="Buffer alone")
    ax.bar(x + 0.2, np.nan_to_num(bcap), 0.38, color=teal, label="Buffer plus disclosed Bank of England capacity")
    for xi, (u, v) in enumerate(zip(a, bcap)):
        ax.text(xi - 0.2, u + 0.012, f"{u:.0%}", ha="center", weight="bold")
        ax.text(xi + 0.2, (v if not np.isnan(v) else 0) + 0.012, f"{v:.0%}" if not np.isnan(v) else "capacity\nnot published", ha="center",
                weight="bold" if not np.isnan(v) else None, fontsize=10 if not np.isnan(v) else 8.5, color="black" if not np.isnan(v) else "#6b7682")
    ax.set_xticks(x, banks); ax.yaxis.set_major_formatter(pct); ax.set_ylim(0, np.nanmax(np.r_[a, bcap]) * 1.18)
    ax.set_ylabel("Share of on-demand retail deposits")
    finish(fig, ax, "Reverse stress test: the 30-day retail run that exhausts the buffer", "chart_reverse_stress.png", ncol=1)

    fig, axes = plt.subplots(1, 3, figsize=(9.6, 3.5), sharey=True)
    from matplotlib.colors import TwoSlopeNorm
    norm = TwoSlopeNorm(vmin=0.4, vcenter=1.0, vmax=2.4)
    for ax, (b, g) in zip(axes, grids.items()):
        ax.grid(False)
        im = ax.imshow(g.to_numpy(), cmap="RdYlGn", norm=norm, aspect="auto")
        ax.set_xticks(range(g.shape[1]), g.columns); ax.set_yticks(range(g.shape[0]), g.index)
        for i in range(g.shape[0]):
            for j in range(g.shape[1]):
                v = g.iat[i, j]
                ax.text(j, i, f"{v:.0%}", ha="center", va="center", fontsize=8.5, weight="bold" if v < 1 else None)
        ax.set_title(b, fontsize=10.5, loc="left"); ax.set_xlabel("Run-off on less stable deposits")
        for sp in ax.spines.values(): sp.set_visible(False)
    axes[0].set_ylabel("Haircut on the buffer")
    fig.suptitle("Stressed LCR: deposit run-off against a haircut on liquid assets (bold = below 100%)", x=0.01, ha="left", weight="bold", fontsize=11.5)
    fig.tight_layout(rect=(0, 0, 1, 0.93)); fig.savefig(OUT / "chart_sensitivity_grid.png", dpi=170); plt.close(fig)

    fig, ax = plt.subplots(figsize=(7.6, 3.9))
    order = ["30 Jun 2025", "30 Sep 2025", "31 Dec 2025", "31 Mar 2026", "30 Jun 2026", "30 Sep 2026"]
    for b, color in zip(banks, [navy, red, teal]):
        d = latest[latest.bank == b].set_index("period").reindex(order).lcr.dropna()
        xs = [order.index(p) for p in d.index]
        ax.plot(xs, d.to_numpy(), marker="o", color=color, label=b)
        ax.annotate(f"{d.iloc[-1]:.0%}", (xs[-1], d.iloc[-1]), textcoords="offset points", xytext=(8, -3), fontsize=9, color=color, weight="bold")
        ax.annotate(f"{d.iloc[0]:.0%}", (xs[0], d.iloc[0]), textcoords="offset points", xytext=(-8, -3), ha="right", fontsize=9, color=color)
    ax.axhline(1.0, color=red, lw=1.0, ls="--")
    ax.set_xticks(range(len(order)), [p.replace(" 20", "\n20") for p in order]); ax.set_xlim(-0.7, len(order) - 0.3)
    ax.yaxis.set_major_formatter(pct); ax.set_ylim(0, 4.6); ax.set_ylabel("Published LCR (12-month average)")
    finish(fig, ax, "Published LCR since mid-2025", "chart_lcr_trend.png")


if __name__ == "__main__":
    main()
