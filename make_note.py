"""Write the analyst note from the model's own output."""
import json
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak

OUT = Path(__file__).parent / "output"
h = json.loads((OUT / "headline.json").read_text())
by = lambda key: {r["bank"]: r for r in h[key]}
rec, mix, st, rev, ns = by("recon"), by("mix"), by("stress"), by("reverse"), by("nsfr")
p = lambda x, d=0: f"{x*100:.{d}f}%"
O, P, M = "OSB Group", "Paragon Bank", "Metro Bank"
NS, MW = "Name-specific run, 30 days", "Market-wide stress, 30 days"
last = {}
for r in h["latest"]:
    last[r["bank"]] = r

body = ParagraphStyle("b", fontName="Helvetica", fontSize=9.6, leading=13.3, spaceAfter=5)
head = ParagraphStyle("h", parent=body, fontName="Helvetica-Bold", fontSize=10.5, spaceBefore=6, spaceAfter=3, textColor=colors.HexColor("#1f3a5f"))
title = ParagraphStyle("t", parent=body, fontName="Helvetica-Bold", fontSize=14, leading=18, spaceAfter=2)
small = ParagraphStyle("s", parent=body, fontSize=8, leading=10.6, textColor=colors.HexColor("#555555"))
GH = '<link href="https://github.com/snurmatov/uk-challenger-bank-liquidity" color="#1155cc"><u>github.com/snurmatov/uk-challenger-bank-liquidity</u></link>'
ts = TableStyle([("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.6), ("FONT", (0, 1), (-1, -1), "Helvetica", 9),
                 ("ALIGN", (1, 0), (-1, -1), "RIGHT"), ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.black),
                 ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2), ("VALIGN", (0, 0), (-1, -1), "BOTTOM")])

S = [Paragraph("Three UK challenger banks, one stress test", title),
     Paragraph("Analyst note by Shukurullo Nurmatov, December 2026. Built from each bank's published Pillar 3 liquidity tables.", small),
     Paragraph("The question", head),
     Paragraph(
         f"OSB Group, Paragon Bank and Metro Bank report liquidity coverage ratios of {p(rec[O]['lcr_published_average_of_ratios'])}, "
         f"{p(rec[P]['lcr_published_average_of_ratios'])} and {p(rec[M]['lcr_published_average_of_ratios'])}, all well above the 100% minimum. "
         f"I rebuilt each ratio from the published lines and asked two things: how far each falls under a common stress, and how large a deposit "
         f"run each bank could absorb before its liquid assets ran out.", body)]

rows = [["", "Published\nLCR", "Market-wide\nstress", "Name-specific\nrun", "7-day run:\nshare of buffer used", "Run that exhausts\nthe buffer"]]
for b in (O, P, M):
    rows.append([b, p(rec[b]["lcr_published_average_of_ratios"]), p(st[b][MW]), p(st[b][NS]),
                 p(st[b]["7-day outflow as share of buffer"]), p(rev[b]["run_to_exhaust_buffer"])])
tb = Table(rows, colWidths=[28*mm, 22*mm, 26*mm, 28*mm, 38*mm, 32*mm]); tb.setStyle(ts)
S += [tb, Spacer(1, 3),
      Paragraph("What I found", head),
      Paragraph(
          f"The answer depends on the test, and that is the main result. On the usual approach, which raises the run-off rates inside the LCR, "
          f"Paragon looks weakest: a name-specific run takes its ratio to {p(st[P][NS])}, against {p(st[O][NS])} at OSB and {p(st[M][NS])} at Metro. "
          f"The reverse stress test ranks the banks differently. OSB's buffer would be exhausted by a run of {p(rev[O]['run_to_exhaust_buffer'])} of its "
          f"on-demand retail deposits, Paragon's by {p(rev[P]['run_to_exhaust_buffer'])} and Metro's by {p(rev[M]['run_to_exhaust_buffer'])}.", body),
      Paragraph(
          f"The two tests disagree because the first inherits each bank's regulatory classification. Paragon reports {p(mix[P]['less_stable_share_of_on_demand'])} "
          f"of its on-demand retail deposits as less stable, against {p(mix[O]['less_stable_share_of_on_demand'])} at OSB and "
          f"{p(mix[M]['less_stable_share_of_on_demand'])} at Metro. That label is not a measure of insurance: a deposit counts as stable only if it is "
          f"FSCS-covered and also sits in an established relationship or a transactional account, and Paragon's annual report says the FSCS covered "
          f"around 95% of its balances. A stress built on the labels therefore punishes Paragon's savings-only model twice.", body),
      Image(str(OUT / "chart_reverse_stress.png"), width=100*mm, height=52.6*mm),
      Paragraph(
          f"Borrowing capacity at the Bank of England changes the picture more than any ratio. Paragon discloses that its pre-positioned assets would "
          f"support £4,168m of drawings; net of the £950m already drawn, that lifts the run it could absorb from {p(rev[P]['run_to_exhaust_buffer'])} to "
          f"{p(rev[P]['run_to_exhaust_buffer_and_boe'])}. OSB and Metro pre-position collateral as well but publish no capacity figure, so I leave "
          f"theirs blank instead of guessing.", body),
      PageBreak(),
      Paragraph("Speed matters as much as size", head),
      Paragraph(
          f"The runs of March 2023 peaked within days, and the PRA's 2026 consultation on liquidity (CP5/26) asks firms to test outflows that peak "
          f"in the first week. In my 7-day scenario the net outflow uses {p(st[O]['7-day outflow as share of buffer'])} of OSB's buffer, "
          f"{p(st[P]['7-day outflow as share of buffer'])} of Paragon's and {p(st[M]['7-day outflow as share of buffer'])} of Metro's. All three "
          f"survive the week on liquid assets alone, although the test assumes the whole buffer can be turned into cash at once.", body),
      Image(str(OUT / "chart_sensitivity_grid.png"), width=172*mm, height=62.7*mm),
      Paragraph(
          "The grid shows where each bank's LCR crosses 100% as the run on less stable deposits deepens and the buffer loses value. Paragon crosses "
          "at a run-off between 20% and 25%, OSB only at 40% with a haircut, and Metro not at all within the range tested.", body),
      Paragraph("Metro and the direction of travel", head),
      Paragraph(
          f"Metro's lead is real but smaller than its headline suggests. Its liquid assets equal {p(mix[M]['hqla_to_retail'])} of retail deposits, about "
          f"three times the share at the other two, yet {p(mix[M]['wholesale_share_of_outflows'])} of its LCR outflows come from business and wholesale "
          f"deposits. Its 2025 average was also lifted by the proceeds of a mortgage sale, and the ratio has since fallen to "
          f"{p(last[M]['lcr'])} at {last[M]['period']}. Paragon's stood at {p(last[P]['lcr'])} at {last[P]['period']} and OSB's at "
          f"{p(last[O]['lcr'])} at {last[O]['period']}.", body),
      Image(str(OUT / "chart_lcr_trend.png"), width=104*mm, height=53.4*mm),
      Paragraph(
          f"Longer-term funding is sound at all three: published net stable funding ratios are {p(ns[O]['nsfr_published'])}, "
          f"{p(ns[P]['nsfr_published'])} and {p(ns[M]['nsfr_published'])}.", body),
      Paragraph("Limits", head),
      Paragraph(
          "All inputs are public Pillar 3 disclosures. They report 12-month averages of month-end figures, and each published LCR is the average of "
          f"twelve monthly ratios, so it cannot be re-derived exactly from the averaged lines: my rebuilt ratios differ from the published ones by "
          f"{abs(rec[O]['gap_pts']):.1f}, {abs(rec[P]['gap_pts']):.1f} and {abs(rec[M]['gap_pts']):.1f} points. Reporting dates and scopes differ "
          "(OSB Group and Metro Bank Holdings at 31 December 2025; the Paragon Bank regulatory group at 30 September 2025). The data stop at 30 days, "
          "with no maturity ladder, no split of insured and uninsured balances by product and no breakdown of liquid assets by type. A stressed LCR "
          "below 100% is not a failure, because the buffer exists to be used. The stress rates are my own judgement, informed by the 2023 runs; they "
          "are not any firm's ILAAP assumptions, and nothing here assesses a firm's compliance with PRA liquidity rules.", body),
      Paragraph(f"Sources: OSB Group Pillar 3 Disclosures (31 December 2025; Q3 2026), Paragon Banking Group Pillar III Disclosures (30 September 2025; "
                f"31 March 2026), Paragon Bank PLC annual report 2025, Metro Bank Holdings Pillar 3 (2025; 30 June 2026). Code, tests and data: {GH}", small)]
SimpleDocTemplate(str(OUT / "Analyst_note_challenger_bank_liquidity.pdf"), pagesize=A4, leftMargin=18*mm, rightMargin=18*mm,
                  topMargin=14*mm, bottomMargin=12*mm, title="Three UK challenger banks, one stress test", author="Shukurullo Nurmatov").build(S)
print("note written")
