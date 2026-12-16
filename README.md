# Liquidity of three UK challenger banks: LCR, a common stress test and a reverse stress test

OSB Group, Paragon Bank and Metro Bank all publish liquidity coverage ratios far above the 100% minimum. I built this model to find out how much of that margin survives a deposit run. It rebuilds each bank's LCR line by line from its published Pillar 3 table (UK LIQ1), reads off the run-off rates each bank applies, and then tests all three on identical terms.

The banks and figures are real and public. The stress scenarios are my own assumptions.

## Results

| | Published LCR | Market-wide stress | Name-specific run | 7-day run: share of buffer used | Run that exhausts the buffer |
|---|---|---|---|---|---|
| OSB Group (Dec 2025) | 170% | 130% | 88% | 56% | 15% |
| Paragon Bank (Sep 2025) | 154% | 125% | 80% | 72% | 19% (45% with Bank of England capacity) |
| Metro Bank (Dec 2025) | 314% | 233% | 153% | 34% | 43% |

The ranking depends on the test, and that is the main finding. Raising the run-off rates inside the LCR makes Paragon look weakest, at 80% in a name-specific run. The reverse stress test, which asks what share of on-demand retail deposits must leave to exhaust the buffer, puts OSB last at 15%, with Paragon at 19% and Metro at 43%.

The two tests disagree because the first inherits each bank's regulatory classification. Paragon reports 88% of its on-demand retail deposits as less stable, against 28% at OSB and 39% at Metro. Under LCR Article 24 a deposit is stable only if it is covered by the FSCS and also sits in an established relationship or a transactional account, so a savings-only bank can hold well-insured deposits that are still classed as less stable. Paragon's annual report says the FSCS covered around 95% of its balances.

Borrowing capacity at the Bank of England matters more than any ratio. Paragon discloses that its pre-positioned assets would support £4,168m of drawings. Net of the £950m already drawn, that lifts the run it could absorb from 19% to 45%. OSB and Metro publish no capacity figure, so theirs is left blank.

Metro's lead is smaller than its headline suggests: 44% of its LCR outflows come from business and wholesale deposits, its 2025 average was lifted by the proceeds of a mortgage sale, and its published LCR fell to 288% by June 2026.

The two-page analyst note is in [`output/Analyst_note_challenger_bank_liquidity.pdf`](output/Analyst_note_challenger_bank_liquidity.pdf).

![Reverse stress test](output/chart_reverse_stress.png)
![LCR under stress](output/chart_lcr_stress.png)
![Sensitivity grid](output/chart_sensitivity_grid.png)
![Deposit classification](output/chart_deposit_mix.png)
![Published LCR trend](output/chart_lcr_trend.png)

## How I checked the numbers

- The lines I entered add to each bank's published total outflows, inflows and net outflows to within £1m.
- Stable retail deposits come out at exactly the 5% rate in the rules at all three banks. Less stable deposits come out at 12% to 13%, above the 10% base rate, which shows each bank reports some higher-outflow balances under Article 25.
- My rebuilt LCRs differ from the published ones by 1.9 points (OSB), 0.1 (Paragon) and 0.9 (Metro). This is expected and I have not tuned it away. LIQ1 reports 12-month averages, and the published LCR is the average of twelve monthly ratios, which is not the same as the ratio of the averaged lines. OSB's own footnote says the LCR cannot be derived from the rows above it.
- The reverse stress test is verified by feeding its answer back into the LCR, which must return exactly 100%.

There are 13 automated tests.

## Method

| Step | What it does |
|---|---|
| Rebuild | LCR = HQLA ÷ (outflows − inflows, with inflows capped at 75% of outflows) |
| 30-day stress | Raises run-off rates to a floor; a bank's own higher rate is never lowered |
| 7-day acute run | Deposit run-off over one week, with collateral, pipeline and inflows pro-rated to 7 days, measured against the buffer alone |
| Reverse stress | Solves for the on-demand retail run that takes the LCR to 100%, replacing the bank's own retail assumptions so that conservative classification is not penalised twice |
| Sensitivity grid | Stressed LCR across less-stable run-off rates of 10% to 40% and buffer haircuts of 0% to 15% |

| Scenario | Stable retail | Less stable retail | Operational wholesale | Non-operational wholesale | Inflows lost |
|---|---|---|---|---|---|
| Market-wide, 30 days | 5% | 15% | own rate | 75% | 50% |
| Name-specific, 30 days | 10% | 25% | 50% | 100% | 25% |
| Acute run, 7 days | 5% | 15% | 25% | 50% | 50% |

The 7-day rates are set with reference to March 2023, when Silicon Valley Bank UK lost about 30% of its deposits in a day and Credit Suisse about 25% in a week. Those were largely uninsured balances, so the rates for insured retail savings are lower. The PRA's 2026 consultation on liquidity (CP5/26) asks firms to test outflows of this kind.

## Files

| File | Purpose |
|---|---|
| `data/liq1_disclosures.csv` | LIQ1 lines for each bank, unweighted and weighted, in £m |
| `data/published_ratios.csv` | Published totals, LCR, NSFR, entity, period and source document |
| `data/latest_key_metrics.csv` | Published LCR and NSFR by quarter since mid-2025 |
| `data/boe_capacity.csv` | What each bank discloses about Bank of England capacity |
| `src/liquidity/model.py` | LCR, run-off rates, scenario engine, reverse stress test, sensitivity grid |
| `src/liquidity/scenarios.py` | The three scenarios |
| `run_analysis.py` | Runs everything; writes the Excel pack and charts |
| `make_note.py` | Builds the analyst note from the model's output |
| `tests/test_liquidity.py` | 13 tests |

```
pip install -r requirements.txt
python run_analysis.py
python make_note.py
python -m pytest -q
```

## Limits

All inputs are public Pillar 3 disclosures, which report 12-month averages of month-end figures for the LCR and four-quarter averages for the NSFR. Reporting dates and scopes differ: OSB Group and Metro Bank Holdings at 31 December 2025, and the Paragon Bank regulatory group at 30 September 2025, because Paragon publishes the full table only at its September year-end.

LCR categories reflect each firm's own classification under Articles 24 and 25, so equal stress rates do not mean equal behavioural stress. The data stop at 30 days: there is no contractual maturity ladder, no intraday view, no split of insured and uninsured balances by product and no breakdown of liquid assets by type, which is why the buffer haircut is shown as a sensitivity and not as a point estimate. The NSFR is compared from published totals and is not rebuilt.

A stressed LCR below 100% is not a failure, because the buffer exists to be used in a stress. The stress rates are my own judgement. They are not any firm's ILAAP or PRA110 assumptions, and nothing here assesses a firm's compliance with the PRA's liquidity rules or its Pillar 2 guidance.

## Sources

OSB Group PLC, Pillar 3 Disclosures, 31 December 2025 and 30 September 2026. Paragon Banking Group PLC, Pillar III Disclosures, 30 September 2025 and 31 March 2026. Paragon Bank PLC, annual report 2025. Metro Bank Holdings PLC, Pillar 3, 2025 and 30 June 2026. PRA Rulebook, Liquidity Coverage Ratio (CRR) Part. PRA CP5/26.

## Author

Shukurullo Nurmatov, MSc Finance and Investment, Durham University. [LinkedIn](https://www.linkedin.com/in/nurmatov-shukurullo) · [GitHub](https://github.com/snurmatov)
