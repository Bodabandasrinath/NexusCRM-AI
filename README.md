# NexusCRM AI

**Intelligent Customer Relationship Management & Predictive Business Intelligence Platform**

NexusCRM AI combines a multi-role enterprise CRM with an automated Data Science & Machine Learning engine, persistent ChromaDB + LangChain RAG business assistant, AI recommendation engine, and filterable Executive Business Intelligence dashboards.

## Documentation
- [System Architecture & Database Blueprint](docs/ARCHITECTURE.md)
- [Production Deployment Guide](docs/DEPLOYMENT.md)

## Implemented Capabilities
- **Authentication & 6-Role RBAC**: JWT access/refresh rotation, bcrypt password hashing, password reset tokens, audit logging, and permission-scoped queries across `Super Admin`, `Admin`, `Sales Manager`, `Sales Representative`, `Customer Support Executive`, and `Data Analyst`.
- **Operational CRM**: Overview dashboard, Customer 360° profiles, Lead management with CSV import/export & conversion, drag-and-drop Kanban Sales Pipeline, Activities, Task reminders, and Support Tickets with SLA & CSAT tracking.
- **Data Science & ML Engine**:
  - Exploratory Data Analysis (missingness, duplicates, IQR/Z-score outliers, Pearson correlations, conversion & industry profiling)
  - Automated Raw -> Processed Data Cleaning Pipeline (`scripts/clean_data.py`)
  - K-Means Customer Segmentation (6 RFM segments + Silhouette validation)
  - Predictive Lead Scoring & Churn Prediction (`LogisticRegression`, `RandomForest`, `XGBoost` with strict train/test leakage prevention + ROC-AUC/Precision/Recall/F1/PR curves)
  - Sales Time-Series Forecasting (`ExponentialSmoothing`, `ARIMA`, optional `Prophet` + MAE/RMSE/MAPE & 95% CI)
  - Customer Lifetime Value (CLV) Regression, Sentiment NLP, and `IsolationForest` Anomaly Detection
  - Versioned `joblib` artifacts + `model_registry` database table
- **Hybrid RAG AI Assistant**: Combines permission-scoped SQL analytics for accurate numbers with ChromaDB vector retrieval over feedback, tickets, activity notes, and CRM playbooks.

## Local Setup & Quickstart

### 1. Environment Configuration
```bash
cp .env.example .env
# Update DATABASE_URL for PostgreSQL (or use sqlite:///./nexuscrm_local.db for quick local evaluation)
```

### 2. Backend Setup, Migrations, Synthetic Data & ML Training
```bash
cd backend
.venv\Scripts\activate  # or: python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
alembic upgrade head
python ../scripts/generate_data.py --scale 1.0
python ../scripts/clean_data.py
python ../scripts/train_models.py
python ../scripts/evaluate_models.py
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. Demo credentials (`Password: NexusDemo123!`):
- Super Admin: `superadmin@nexuscrm.ai`
- Sales Manager: `manager@nexuscrm.ai`
- Sales Representative: `rep1@nexuscrm.ai`
- Support Executive: `support1@nexuscrm.ai`
- Data Analyst: `analyst@nexuscrm.ai`

### 4. Running Verification Tests
```bash
backend\.venv\Scripts\python.exe -m pytest tests/ -v
cd frontend && npm run build
```
