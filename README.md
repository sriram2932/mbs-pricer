# MBS Pricer

A mortgage-backed security is a claim on a pool of home loans. Every month the borrowers pay interest and some principal, and that money passes through to the investor. The awkward part is that borrowers can prepay. When rates fall they refinance and hand your principal back early, right when you least want it. When rates rise they sit tight and you are stuck with a below-market coupon for longer.

I built this to price that behaviour properly instead of just reading about it. It projects monthly cash flows for a pool, prices them at a yield, solves the yield back from a price, and shows how price, weighted average life and duration move when prepayments speed up or rates shift.

The pools are made up. All four sample pools are numbers I typed in to show a current coupon pool, a premium pool, a discount pool and a 15 year pool. There is no live market data, no real security behind any of them, and nothing here is financial advice. It is a learning model with simplified assumptions, stated plainly below.

## What it does

- Loads pools from JSON or CSV. The same sample data ships in both forms, and a test checks they agree.
- Projects monthly cash flows: investor interest at the pass-through coupon, scheduled principal from the level borrower payment, and prepaid principal on top.
- Models prepayments with the PSA ramp, or with one flat CPR if you prefer. Loan age matters, so a seasoned pool starts further up the ramp.
- Prices a pool per 100 of current balance at a yield you choose, and solves for the yield that matches a target price.
- Reports weighted average life, Macaulay and modified duration, convexity and DV01.
- Runs prepayment sensitivity: the same pool at 0 to 400 PSA, yield held fixed.
- Runs rate sensitivity two ways. Static holds prepayments fixed, like a normal bond. Responsive lets prepayments react to the rate move, which is where negative convexity shows up.
- Validates the pool file: hard errors for impossible pools, warnings for smells like a very wide fee strip.

Standard library only. No dependencies to install.

## Run it

```bash
python3 scripts/demo.py
python3 -m mbs_pricer list
python3 -m mbs_pricer compare
python3 -m mbs_pricer price premium
python3 -m mbs_pricer price current --target-price 100
python3 -m mbs_pricer price premium --psa 300
python3 -m mbs_pricer price discount --cpr 6
python3 -m mbs_pricer cashflows premium --months 12
python3 -m mbs_pricer cashflows current --format csv
python3 -m mbs_pricer sensitivity premium
python3 -m mbs_pricer sensitivity discount --format markdown
python3 -m mbs_pricer validate
python3 -m mbs_pricer --file data/sample_pools.csv compare
```

Pool names can be partial. `premium`, `discount` and `current` all work.

Exit code 0 means fine, 1 means validate found warnings, 2 means bad input. A premium pool losing value when prepayments speed up is a finding, not an error, so price still exits 0.

Run the tests with `python3 -m unittest discover -s tests`, or `pip install -r requirements-dev.txt` and then `python3 -m pytest`. There are 57 tests.

## The sample pools, as they came out

All four priced at a 5.20% yield, each at its own base PSA. That yield is just a sample assumption I picked so the four pools can be compared on one line.

| Pool | Coupon | Price | WAL (yrs) | Modified duration | DV01 |
|---|---:|---:|---:|---:|---:|
| Current coupon 30 year | 5.500% | 101.706 | 7.16 | 5.66 | 0.0576 |
| Premium 30 year | 6.500% | 105.638 | 5.17 | 4.28 | 0.0452 |
| Discount 30 year | 4.000% | 92.969 | 7.48 | 5.97 | 0.0555 |
| 15 year pool | 5.000% | 99.159 | 4.95 | 4.21 | 0.0418 |

A few things worth noticing:

- Faster prepayments hurt the premium pool and help the discount pool. At 0 PSA the premium pool is worth 114.363, because that fat 6.5% coupon runs for years. At 400 PSA it is 102.947. The principal comes back at par, so every early dollar kills a dollar that was earning above-market interest. The discount pool goes the other way: 88.366 at 0 PSA, 97.254 at 400 PSA. Getting par back early for something you bought below par is good news. Same prepayments, opposite sign, and the only difference is whether the price starts above or below 100.
- Weighted average life collapses as speed rises. The premium pool runs 17.94 years at 0 PSA and 2.49 years at 400 PSA. A 30 year mortgage pool is almost never a 30 year investment.
- Convexity flips sign once prepayments react to rates. Hold prepayments fixed and the premium pool has convexity of +27, like any normal bond. Let prepayments respond and it becomes -132, and effective duration drops from 4.28 to 2.83 years. Rates fall 100bp and the static price jumps to 110.305, but the responsive price only reaches 108.056 because borrowers refinance and cut the rally short. Rates rise 200bp and the responsive price falls to 94.952, below the static 97.150, because the pool extends: weighted average life stretches from 5.17 to 11.30 years. Heads you win less, tails you lose more. That is the MBS trade in one paragraph.
- Price is exactly 100 when the yield equals the pass-through coupon, at any prepayment speed. I use it as a test. Every dollar of principal earns the coupon until the month it comes back, so discounting at the coupon rate has to give par. If that ever breaks, the cash flow engine is wrong.
- The fee strip is visible in the inputs. Borrowers in the premium pool pay a 7.0% WAC, investors get 6.5%, and the 0.5 point gap is servicing and guarantee fees. Pricing off the WAC instead of the pass-through coupon would overstate every cash flow.

## How the numbers are defined

- Borrower payment: one level monthly payment from the current balance, the WAC and the remaining term (WAM). It stays fixed as the balance falls, so scheduled principal grows over time.
- Investor interest: beginning balance times the pass-through coupon over 12. Scheduled principal is the borrower payment minus gross interest at the WAC.
- PSA ramp: at 100 PSA, CPR is 0.2% in month one of the loan's life, rises 0.2 points a month, and levels at 6% from month 30. 200 PSA is twice that at every age. Seasoning (WALA) sets where on the ramp the pool starts.
- SMM: the monthly prepayment rate, 1 minus (1 minus CPR) to the power 1/12. Prepaid principal is SMM times the balance after scheduled principal.
- Price: present value of investor cash flows at a nominal annual yield compounded monthly, quoted per 100 of current balance. Yield from price is solved by bisection.
- Weighted average life: principal-weighted average month principal comes back, in years. Duration and convexity are the standard cash flow formulas, and effective duration reprices at yield plus and minus 25bp.
- Responsive prepayments: a made up rule, not a fitted model. A 1 point fall in rates multiplies CPR by 1.5, a 1 point rise halves it, clamped between 0.2 and 4 times base. It exists to show the direction and rough size of negative convexity, not to forecast anyone's refinancing.

## Honest limits

- Sample data only. The pools are invented, the 5.20% comparison yield is an assumption, and real pools price off loan-level detail this model never sees: loan size, credit, geography, servicer behaviour, burnout.
- One WAC, one WAM, one WALA per pool. Real pools are thousands of loans with a spread around every average, and the spread changes who prepays first.
- No defaults, no delinquency, no credit losses, no advances. Agency pass-throughs hide most of that behind a guarantee, which is why this simplification is common for learning, but it is still a simplification.
- No accrued interest, settlement dates, payment delay or factor dates. Real MBS trading has all of those, and they move prices by small but real amounts.
- The refinancing response is a straight line I chose. Real prepayment models are fitted to history and still get surprised. Treat the responsive numbers as a teaching aid.
- Yield here is a single discount rate for every month. No yield curve, no option-adjusted spread, no Monte Carlo paths. That is the next level up from this repo, and I have not built it.

## Layout

- `mbs_pricer/model.py` holds the pool type, loading and validation.
- `mbs_pricer/cashflow.py` holds the PSA ramp, SMM conversion and the monthly projection.
- `mbs_pricer/pricing.py` holds pricing, the yield solver, duration, convexity and sensitivity.
- `mbs_pricer/report.py` renders text, Markdown, CSV and JSON.
- `mbs_pricer/cli.py` is the command line.
- `data/` has the sample pools in JSON and CSV.
- `examples/` has a comparison table, the premium sensitivity tables, and cash flows.
- `tests/` has 57 tests across prepayments, cash flows, pricing, sensitivity, loading, reports and the CLI.
