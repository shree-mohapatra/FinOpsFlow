# FinOpsFlow — Cloud Cost Intelligence & Unit Economics Engine

**FinOpsFlow** is an end-to-end FinOps analytics & unit economics platform that ingests multi-cloud billing exports (**AWS CUR** & **Azure Cost Management**), normalizes them into the **FinOps Foundation FOCUS 1.0** schema using **Python & Apache Arrow**, loads them into a high-speed **DuckDB** columnar OLAP warehouse, joins spend with **Daily Active Users & API telemetry** in **dbt**, detects spend spikes via **Isolation Forest**, and surfaces executive **Sankey**, **Waterfall**, and **Unit Economics** views in a **React + Vite** dashboard.

---

## Architecture & 4-Week Implementation

| Phase | Module | Implementation |
| :--- | :--- | :--- |
| **Week 1** | Billing Ingestion & OLAP Setup | [`generate_billing.py`](src/finopsflow/ingestion/generate_billing.py) generates obfuscated AWS CUR, Azure Cost Management, and App Telemetry Parquet files; [`warehouse.py`](src/finopsflow/olap/warehouse.py) loads sorted columnar tables into DuckDB. |
| **Week 2** | FOCUS 1.0 Normalization & dbt | [`normalizer.py`](src/finopsflow/focus/normalizer.py) and [`schema.py`](src/finopsflow/focus/schema.py) normalize AWS CUR (`lineItem/UnblendedCost`, `savingsPlan/...`) and Azure (`CostInBillingCurrency`, `MeterCategory`) into strict **FOCUS 1.0**; [`dbt_project/`](dbt_project/) aggregates by Day, Account, ServiceCategory, and Business Unit. |
| **Mid-Project Review** | Parity Audit & 10M Benchmark | [`validator.py`](src/finopsflow/focus/validator.py) proves AWS EC2 and Azure VM map identically to FOCUS 1.0; [`benchmark.py`](src/finopsflow/olap/benchmark.py) benchmarks `SUM(EffectiveCost) GROUP BY month` over **10,000,000 rows** in `< 1s` in DuckDB. |
| **Week 3** | Unit Economics & API | [`fct_unit_economics.sql`](dbt_project/models/marts/fct_unit_economics.sql) allocates direct and shared DB/networking spend across **Premium** and **Standard** users (`60% API share + 40% DAU share`), exposing the **~+40% Cost per Premium User** spike caused by Release `v2.14.0`. |
| **Week 4** | Anomaly Detection & Dashboard | [`detector.py`](src/finopsflow/anomaly/detector.py) runs **scikit-learn Isolation Forest** + webhook dispatch; [`dashboard/`](dashboard/) renders interactive SVG **Sankey**, **Waterfall**, **Unit Economics**, **Anomaly Feed**, and **Audit/Benchmark** views. |

---

## Quick Start

### 1. Run the Full End-to-End Pipeline (Weeks 1–4 + 10M Benchmark)

```powershell
cd c:\Users\itish\Downloads\DA_project\finopsflow
.\.venv\Scripts\python.exe run_pipeline.py
```

### 2. Run Automated Tests (FOCUS Parity, Unit Cost Reconciliation, Isolation Forest)

```powershell
.\.venv\Scripts\pytest.exe -v
```

### 3. Launch Live DuckDB API + React Dashboard

```powershell
# Terminal 1: FastAPI backend backed by data/finopsflow.duckdb
.\.venv\Scripts\uvicorn.exe finopsflow.api.server:app --app-dir src --port 8000

# Terminal 2: React + Vite dashboard
cd dashboard
npm run dev
```
