# Three-minute walkthrough

**Open the Command Center.** Pick Downtown Loop and find one ingredient where the stockout forecast precedes the next delivery. Explain which dishes share it and why their contribution margins matter.

**Open Pipeline.** Follow a POS line through the recipe bill of materials and compare its expected usage with a scale reading. Show an Iceberg snapshot and the ingredient-hour mart. The React dashboard runs the local engine. Use Kafka UI and Spark logs separately when demonstrating Compose.

**Inject a discrepancy.** Select a weight discrepancy, follow its alert and inspect the Digital Menu. A residual identifies an unexplained movement. The operator still has to establish the cause.

**Open Impact.** Read waste, revenue and lost sales from the two simulated ledgers. Show how menu-value change, unfilled demand avoided and extra discounts reconcile to the net revenue change. Cite the run duration and store. For a repeatable comparison, use the fixed-date, seed-42 replay documented in the README.

**Close with forecast evaluation.** Show the cost-weighted forecast error and interval coverage beside the same-hour-last-week baseline. Explain why the weekly baseline remains a credible alternative on these synthetic trading patterns.
