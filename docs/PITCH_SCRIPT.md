# Pitch video script (about 3 minutes) and demo walkthrough

**Setup:** open the live app at 10x speed on the Command Center. Have the Impact tab ready.

## 0:00 – The problem (20s)
"Restaurants throw away 4–10% of the food they buy, and they still run out of best-sellers at 8pm. Ventory tracks inventory today. It tells you what *happened*. Grig's clients need something that acts *before* it happens."

## 0:20 – Architecture (35s) → *Pipeline tab*
"Every POS ticket and every smart-scale reading is a Kafka event. Spark Structured Streaming merges the two streams each micro-batch. It compares what the POS says we used with what the scale says we lost. The merged data lands in Apache Iceberg tables on MinIO. dbt builds hourly sales velocity and depletion marts. Then a LightGBM quantile model and Prophet forecast demand. Everything is open source and runs on one laptop with `docker compose up`."
- Show the topology counters ticking, the Iceberg snapshots growing, and the dbt DAG timings.
- Run the **Shrinkage by ingredient** preset in the SQL console. That is a live query on Iceberg.

## 0:55 – Real-time anomaly (35s) → *Command Center*
"Watch what happens if someone walks off with salmon."
- Click **Inject anomaly → Weight discrepancy**.
- Within one or two micro-batches a **critical SHRINKAGE** alert appears: the scale measured more depletion than POS sales explain.
- Inject **Cold-chain breach**. The temperature-streak detector fires, and the affected lots lose shelf life.

## 1:30 – The menu reacts (40s) → *Spoilage Matrix → Digital Menu*
"Those lots now expire sooner. The optimiser projects each lot against forecast demand, sees surplus that will spoil, and promotes dishes that use it, with a Spoilage Saver discount."
- On the Spoilage Matrix, click an ingredient. Show the p10–p90 band, the projected on-hand line, and the red stockout marker with an exact time.
- On the Digital Menu, show the green promoted cards, the hidden dishes (margin protection) and the optimiser's reasoning overlay.

## 2:10 – Verified business metrics (35s) → *Business Impact*
"This isn't a slide claim. A shadow reactive kitchen gets the same customers and stock, but no forecasts and no dynamic menu. The difference is measured: X% less waste, Y% more revenue, Z dollars of lost sales recovered by auto-POs. That annualises to about $N per store."

## 2:45 – Close (15s)
"Kafka, Spark, Iceberg, dbt, LightGBM and Prophet, all version-controlled and tested: 25 pipeline tests and 28 API tests, plus a real dbt build with 19 passing nodes. Ventory stops counting waste and starts preventing it."

---

### Recording checklist
- [ ] Reset the simulation (↺), set speed to 10x and let it run for about 2 minutes before recording so the charts fill.
- [ ] Record at 1440p. Use the browser at 90% zoom on a 1920-wide screen.
- [ ] Optionally record `docker compose ps`, Kafka UI topics and the MinIO bucket `warehouse/` to show the Docker stack.
