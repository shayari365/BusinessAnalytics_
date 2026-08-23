# BusinessAI Analytics

A Flask-based business analytics dashboard that accepts CSV/XLS/XLSX files and provides:

- Data validation and cleaning
- Revenue and profit KPIs
- Sales trends
- Product performance
- Customer analytics
- Sales forecasting using a trend model
- Customer segmentation using K-Means
- Inventory insights
- AI-style business insight generation using explainable rules

## Run

Windows PowerShell:

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Open:

http://127.0.0.1:5000

## Recommended dataset columns

The app automatically detects common names.

Useful columns include:

- Date / Order Date
- Sales / Revenue / Amount
- Product / Product Name
- Customer / Customer ID
- Quantity / Qty
- Profit
- Stock / Inventory

The application also works with partial datasets; unavailable analytics are simply skipped.
