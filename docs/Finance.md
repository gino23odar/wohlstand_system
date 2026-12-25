# Tracking wealth in Wohlstand

Finance accepts manual totals in PEN and USD. It needs no bank credentials, market feed, model or exchange-rate service. Data is stored in the local SQLite file with the rest of the workspace. Keep it outside the Git clone. Use the isolated demo for examples and screenshots.

## Recording a period

1. Choose **Add balance**. For a single date, record liquid funds, investments, other assets and outstanding debts. Use positive numbers for debts. Count an asset in one category only.
2. Choose **Add cash flow**. Enter the month's total income and expenses. Exclude internal transfers. You may update the current month as it progresses. Finalize the totals when the month ends. The app cannot infer whether a prior month is complete.
3. Enter at least one amount per row, using zero for none. A blank currency within a filled row contributes zero. Supply the period's PEN per USD for nonzero dollar amounts. Each record keeps its own rate. The app stores amounts as decimal strings with up to two decimal places, rates with up to six and rounds each converted category to cents, half up.
4. Use **Edit** to correct a record or its period. One balance per day and one cash flow per month are allowed, through the current date in Lima. A conflicting edit leaves both records intact. **Remove** requires confirmation. There is no in-app undo for financial edits or removals.

## Reading the dashboard

| Figure | Definition |
|---|---|
| Net worth | Liquid funds + investments + other assets − debts |
| Change | Latest net worth − preceding net worth, including exchange rate differences |
| Monthly cash flow | Income − expenses for the latest recorded month |
| Savings rate | 100 × cash flow / income. Unavailable with zero income |
| Cash runway | Liquid funds / expenses for the last complete calendar month ending on or before the balance date. Unavailable if that month is missing or expenses are zero |
| Target gap | Positive difference between the linked target and net worth. Zero when met. Unavailable without a balance |

A mid-March balance uses February expenses. A March 31 balance uses March once March has ended in Lima. A missing month stays missing. Chart bars are ordered by recorded period and use equal spacing, even across gaps. Tables show the most recent record first. The **Older** and **Newer** controls page through 12 entries at a time.

## Linking to a goal

Choose **Use net worth in Profile**, enter a PEN target and optionally set a protective minimum. Review and save to replace the manual wealth reading with the latest net worth. Link a roadmap goal to Financial wealth to apply that area's score. Changes to the latest balance then update the next schedule projection without regenerating research. A deleted balance falls back to the preceding snapshot. With no readings, a configured minimum calls for review.

To disconnect, edit Financial wealth in Profile, clear the link and enter a manual measurement, or clear the measurement fields to use only the weight. No financial amounts are added to model prompts or events. Text you type into a research goal or excerpt may appear in its draft prompt.

## Acceptance check

Use synthetic totals. Enter 1,000 PEN and 100 USD in liquid funds with a rate of 3.50, zero investments, zero other assets and 250 PEN in debts. The balance should show 1,350 PEN liquid and 1,100 PEN net worth. For the applicable completed month, enter 1,500 PEN income and 900 PEN expenses. Expect 600 PEN cash flow, a 40% savings rate and 1.50 months of runway. Link a 2,000 PEN target and check for a 900 PEN gap.

Run `python -m unittest test_finance -v`. The tests cover stored precision, corrections and rollbacks, stale writes, period ordering, missing months, limits, privacy and access controls. The first launch on an existing workspace creates an empty finance table without seeding records.
