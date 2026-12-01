# NexusCRM AI — System Architecture & Engineering Blueprint

## 1. Requirements Analysis & Core Design Principles

NexusCRM AI combines five tightly integrated pillars backed by real relational data (PostgreSQL):

1. **Operational CRM**: Multi-role CRUD, CSV import/export, Kanban sales pipeline, activity timelines, task reminders, and support ticket lifecycle.
2. **Data Engineering & EDA**: Automated ingestion, raw vs. processed data separation, missing/duplicate/outlier handling, statistical profiling, and interactive EDA visualizations.
3. **Predictive Machine Learning**: Offline-trained, versioned models (`joblib` + `model_registry` table) with strict train/test leakage prevention:
   - Customer Segmentation (K-Means on RFM + CLV features, silhouette evaluation)
   - Predictive Lead Scoring (Logistic Regression, Random Forest, XGBoost; 0–100 score + Hot/Warm/Cold + feature drivers + ROC-AUC/PR)
   - Customer Churn Prediction (Logistic Regression, Random Forest, XGBoost; clearly separated from confirmed churn)
   - Sales Forecasting (Exponential Smoothing, ARIMA, optional Prophet; MAE/RMSE/MAPE + confidence intervals)
   - Customer Lifetime Value (CLV) Estimation
   - Customer Sentiment & Complaint NLP (Hugging Face Transformers / pipeline)
   - Anomaly Detection (Isolation Forest across revenue, transactions, leads, and support spikes)
4. **Hybrid RAG Business Assistant**:
   - **Structured numeric queries** -> Permission-scoped SQL & Python analytics functions (never guessed from vector chunks).
   - **Unstructured context** (feedback, ticket threads, call/meeting notes, company knowledge) -> LangChain + ChromaDB vector retrieval + LLM synthesis with citations and explicit unavailability reporting.
5. **Intelligent Recommendation Engine & Executive BI**:
   - Rule + ML-driven prioritized recommendations derived from live database & model prediction tables.
   - Filterable Executive BI dashboard (`date_range`, `sales_rep`, `industry`, `segment`, `lead_source`).

---

## 2. High-Level System Architecture

```
+-------------------------------------------------------------------------+
|                       Frontend (React + TypeScript)                     |
|  Tailwind CSS | shadcn/ui | Recharts | Plotly | React Router | Axios    |
|  12 Modules: Overview, Customers, Leads, Pipeline, Activities, Tasks,   |
|  Tickets, Data Analytics, Machine Learning, AI Assistant, Reports,      |
|  Settings (Light/Dark theme, RBAC-aware UI)                             |
+------------------------------------+------------------------------------+
                                     | HTTPS / REST + JWT Bearer
                                     v
+-------------------------------------------------------------------------+
|                       FastAPI Backend (Python 3.12)                     |
|  Middleware: CORS | Rate Limiter (SlowAPI) | Audit Logger | JWT Auth    |
|                                                                         |
|  +-----------------+  +-------------------+  +-----------------------+  |
|  | CRM REST APIs   |  | Analytics & EDA   |  | ML Inference &        |  |
|  | Auth, Customers |  | Pandas/NumPy/SciPy|  | Registry Service      |  |
|  | Leads, Deals,   |  | Cleaning Pipeline |  | (Joblib Artifacts)    |  |
|  | Tickets, Tasks  |  | SQL Views         |  |                       |  |
|  +--------+--------+  +---------+---------+  +-----------+-----------+  |
|           |                     |                        |              |
|  +--------v---------------------v------------------------v-----------+  |
|  |               Hybrid RAG & Recommendation Engine                  |  |
|  |  LangChain | Query Router (SQL Analytics vs Vector) | LLM Client  |  |
|  +--------+----------------------------------------------+-----------+  |
+-----------|----------------------------------------------|--------------+
            | SQLAlchemy 2.0 + Alembic                     | Persistent
            v                                              v
+-------------------------------+            +----------------------------+
|       PostgreSQL 16           |            |         ChromaDB           |
|  19 Normalized Tables         |            |  Ticket, Feedback, Note,   |
|  6 Analytical SQL Views       |            |  & CRM Entity Embeddings   |
+-------------------------------+            +----------------------------+
```

---

## 3. Database Architecture (19 Tables + 6 Analytical Views)

### Core Identity & Security
1. `roles` (`id`, `name`, `description`, `created_at`)
2. `permissions` (`id`, `role_id`, `resource`, `action`, `scope`, `created_at`)
3. `users` (`id`, `email`, `full_name`, `hashed_password`, `role_id`, `is_active`, `reset_token_hash`, `reset_token_expires_at`, `last_login_at`, `created_at`, `updated_at`)
4. `audit_logs` (`id`, `user_id`, `action`, `resource_type`, `resource_id`, `details_json`, `ip_address`, `created_at`)

### Operational CRM
5. `products` (`id`, `sku`, `name`, `category`, `unit_price`, `is_recurring`, `billing_cycle`, `created_at`)
6. `customers` (`id`, `customer_code`, `name`, `email`, `phone`, `company`, `industry`, `location`, `customer_type`, `signup_date`, `status` [`active`, `inactive`, `churned_confirmed`], `total_revenue`, `clv_predicted`, `clv_tier`, `assigned_rep_id`, `is_synthetic`, `created_at`, `updated_at`)
7. `leads` (`id`, `lead_code`, `full_name`, `email`, `phone`, `company_name`, `industry`, `company_size`, `lead_source`, `location`, `budget`, `status` [`New`, `Contacted`, `Qualified`, `Proposal`, `Negotiation`, `Converted`, `Lost`], `assigned_rep_id`, `converted_customer_id`, `converted_at`, `is_synthetic`, `created_at`, `updated_at`)
8. `deals` (`id`, `deal_code`, `title`, `customer_id`, `lead_id`, `product_id`, `stage` [`New Lead`, `Qualified`, `Proposal Sent`, `Negotiation`, `Closed Won`, `Closed Lost`], `value`, `probability`, `expected_close_date`, `actual_close_date`, `assigned_rep_id`, `stage_history_json`, `is_synthetic`, `created_at`, `updated_at`)
9. `sales_activities` (`id`, `activity_type` [`call`, `meeting`, `email`, `follow_up`, `note`, `interaction`], `subject`, `description`, `outcome`, `customer_id`, `lead_id`, `deal_id`, `owner_id`, `occurred_at`, `created_at`)
10. `tasks` (`id`, `title`, `description`, `due_date`, `priority`, `status` [`pending`, `in_progress`, `completed`, `cancelled`], `assigned_to_id`, `customer_id`, `lead_id`, `deal_id`, `reminder_at`, `created_at`, `updated_at`)
11. `support_tickets` (`id`, `ticket_code`, `subject`, `description`, `priority` [`low`, `medium`, `high`, `urgent`], `status` [`Open`, `In Progress`, `Resolved`, `Closed`], `category`, `customer_id`, `assigned_to_id`, `opened_at`, `resolved_at`, `resolution_hours`, `csat_score`, `is_synthetic`, `created_at`, `updated_at`)
12. `transactions` (`id`, `transaction_code`, `customer_id`, `deal_id`, `product_id`, `amount`, `currency`, `status` [`completed`, `refunded`, `pending`, `failed`], `transaction_date`, `payment_method`, `is_synthetic`, `created_at`)
13. `customer_feedback` (`id`, `customer_id`, `ticket_id`, `channel`, `rating`, `comment`, `sentiment_label` [`positive`, `neutral`, `negative`], `sentiment_score`, `complaint_category`, `submitted_at`, `is_synthetic`, `created_at`)
14. `notifications` (`id`, `user_id`, `title`, `message`, `severity` [`info`, `warning`, `critical`], `category`, `is_read`, `link_url`, `created_at`)

### Machine Learning & Intelligence
15. `model_registry` (`id`, `model_name`, `model_type`, `algorithm`, `version`, `artifact_path`, `metrics_json`, `feature_names_json`, `training_rows`, `is_active`, `trained_at`, `created_by_id`)
16. `customer_segments` (`id`, `customer_id`, `model_version_id`, `cluster_id`, `segment_name` [`High-Value Customers`, `Loyal Customers`, `Potential Customers`, `New Customers`, `At-Risk Customers`, `Low-Engagement Customers`], `recency_days`, `frequency`, `monetary_value`, `silhouette_score`, `assigned_at`)
17. `lead_predictions` (`id`, `lead_id`, `model_version_id`, `conversion_probability`, `lead_category` [`Hot`, `Warm`, `Cold`], `top_factors_json`, `predicted_at`)
18. `churn_predictions` (`id`, `customer_id`, `model_version_id`, `churn_probability`, `risk_category` [`Low Risk`, `Medium Risk`, `High Risk`], `is_confirmed_churn`, `contributing_factors_json`, `recommended_actions_json`, `predicted_at`)
19. `sales_forecasts` (`id`, `model_version_id`, `algorithm`, `granularity` [`monthly`, `quarterly`], `period_start`, `period_end`, `actual_revenue`, `predicted_revenue`, `lower_ci`, `upper_ci`, `mae`, `rmse`, `mape`, `generated_at`)

### Analytical SQL Views
- `v_executive_kpis`: live aggregates for customers, leads, deals, won revenue, active pipeline, conversion rate, open tickets, pending tasks.
- `v_monthly_revenue`: monthly completed transaction totals, deal wins, transaction counts.
- `v_lead_funnel`: lead counts & conversion percentages grouped by status, source, and industry.
- `v_customer_rfm`: per-customer recency (days), frequency (completed tx count), monetary value, avg order value, open/total tickets.
- `v_sales_rep_performance`: per-rep leads assigned, converted, deals won/lost, revenue closed, win rate.
- `v_support_metrics`: ticket counts by status/priority, mean resolution hours, average CSAT.

---

## 4. RBAC Permission Matrix

| Capability | Super Admin | Admin | Sales Manager | Sales Rep | Support Exec | Data Analyst |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| User & Role Admin / Audit Logs | Full | Manage (non-SA) | Read Team | - | - | - |
| Customers (Read / Write) | Full | Full | Team/All Read+Write | Assigned | Read + Notes | Read Only |
| Leads & Pipeline Deals | Full | Full | All + Assign | Own/Assigned | Read Only | Read Only |
| Activities & Tasks | Full | Full | Team + Own | Own | Own/Ticket | Read Only |
| Support Tickets | Full | Full | Read | Read | Full | Read Only |
| EDA / Analytics / BI Dashboards | Full | Full | Sales/Rev | Own Metrics | Support Metrics | Full |
| ML Training / Model Registry | Full | Full | View Predictions | View Lead/Churn | View Churn | Full Train/Eval |
| RAG AI Assistant | Full Scope | Full Scope | Sales/Customer Scope | Assigned Scope | Support Scope | Full Analytical Scope |

---

## 5. ML & Data Science Anti-Leakage Design

- **Strict Split Before Preprocessing**: Train/test split (stratified for classification, chronological for sales forecasting) occurs *before* imputation, scaling, target/one-hot encoding, or SMOTE/class-weighting.
- **Scikit-learn `Pipeline` + `ColumnTransformer`**: All preprocessing fits only on `X_train` and is serialized inside the `.joblib` artifact alongside `feature_names` and metadata.
- **No Request-Time Training**: API prediction endpoints load the active versioned `.joblib` model from `models/` via `ModelRegistryService`; training runs only via `scripts/train_models.py` or explicit admin/analyst training job endpoints.
- **Confirmed vs. Predicted Churn Separation**: `customers.status == 'churned_confirmed'` represents historical ground-truth churn; `churn_predictions` stores forward-looking risk probabilities on active customers.

---

## 6. Hybrid RAG Architecture

1. **Vector Store (ChromaDB)**: Indexes `customer_feedback`, `support_tickets`, `sales_activities` notes, customer/account summaries, and CRM policy/playbook docs with metadata (`entity_type`, `entity_id`, `owner_id`, `industry`, `created_at`).
2. **Query Router**:
   - Classifies incoming question into `analytical_sql`, `semantic_rag`, or `hybrid`.
   - Enforces the caller's RBAC scope on both SQL queries and ChromaDB metadata filters.
   - Executes validated read-only SQL/analytics functions for counts, revenue comparisons, top customers, rep performance, forecasts, and churn lists.
   - Returns structured response: `answer`, `metrics`, `records`, `chart_spec`, `explanation`, `recommended_actions`, `sources`, and explicit limitation notice if data/LLM key is absent.
