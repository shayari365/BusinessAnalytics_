import os
import uuid
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from flask import Flask, jsonify, render_template, request
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024  # 25 MB

ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls"}


def allowed_file(filename):
    return Path(filename).suffix.lower() in ALLOWED_EXTENSIONS


def read_file(path):
    ext = Path(path).suffix.lower()
    if ext == ".csv":
        return pd.read_csv(path)
    return pd.read_excel(path)


def find_column(df, candidates):
    normalized = {str(c).strip().lower().replace(" ", "_"): c for c in df.columns}
    for candidate in candidates:
        key = candidate.lower().replace(" ", "_")
        if key in normalized:
            return normalized[key]
    # fuzzy match
    for key, original in normalized.items():
        for candidate in candidates:
            c = candidate.lower().replace(" ", "_")
            if c in key or key in c:
                return original
    return None


def prepare_data(df):
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]

    date_col = find_column(df, [
        "date", "order_date", "transaction_date", "sale_date", "invoice_date",
        "created_at", "datetime", "timestamp"
    ])
    sales_col = find_column(df, [
        "sales", "sale", "revenue", "amount", "total_sales", "total_amount",
        "net_sales", "price"
    ])
    quantity_col = find_column(df, [
        "quantity", "qty", "units", "units_sold", "order_quantity"
    ])
    product_col = find_column(df, [
        "product", "product_name", "item", "item_name", "sku", "product_id"
    ])
    customer_col = find_column(df, [
        "customer", "customer_id", "customer_name", "client", "client_id"
    ])
    profit_col = find_column(df, [
        "profit", "gross_profit", "net_profit", "profit_amount"
    ])
    stock_col = find_column(df, [
        "stock", "inventory", "inventory_level", "stock_quantity", "current_stock"
    ])

    warnings_list = []

    if date_col:
        df[date_col] = pd.to_datetime(df[date_col], errors="coerce")
        bad_dates = int(df[date_col].isna().sum())
        if bad_dates:
            warnings_list.append(f"{bad_dates} invalid/missing date values were removed.")
            df = df.dropna(subset=[date_col])

    if sales_col:
        df[sales_col] = (
            df[sales_col].astype(str)
            .str.replace(",", "", regex=False)
            .str.replace(r"[₹$€£]", "", regex=True)
            .str.strip()
        )
        df[sales_col] = pd.to_numeric(df[sales_col], errors="coerce")
        bad_sales = int(df[sales_col].isna().sum())
        if bad_sales:
            warnings_list.append(f"{bad_sales} invalid sales values were removed.")
            df = df.dropna(subset=[sales_col])

    for col in [quantity_col, profit_col, stock_col]:
        if col:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    before = len(df)
    df = df.drop_duplicates()
    duplicates_removed = before - len(df)
    if duplicates_removed:
        warnings_list.append(f"{duplicates_removed} duplicate rows were removed.")

    if sales_col:
        df = df[df[sales_col] >= 0].copy()

    if quantity_col:
        df[quantity_col] = df[quantity_col].fillna(0)

    return {
        "df": df,
        "date_col": date_col,
        "sales_col": sales_col,
        "quantity_col": quantity_col,
        "product_col": product_col,
        "customer_col": customer_col,
        "profit_col": profit_col,
        "stock_col": stock_col,
        "warnings": warnings_list,
    }


def money(value):
    return round(float(value or 0), 2)


def make_insights(data):
    df = data["df"]
    date_col = data["date_col"]
    sales_col = data["sales_col"]
    product_col = data["product_col"]
    profit_col = data["profit_col"]
    stock_col = data["stock_col"]
    quantity_col = data["quantity_col"]

    insights = []

    if not sales_col:
        return [{
            "type": "warning",
            "title": "Sales column not detected",
            "text": "Add a column such as Sales, Revenue, Amount, or Total Sales for revenue analytics."
        }]

    total_sales = df[sales_col].sum()

    if date_col and len(df) >= 2:
        daily = df.groupby(df[date_col].dt.to_period("M"))[sales_col].sum()
        if len(daily) >= 2 and daily.iloc[-2] != 0:
            growth = (daily.iloc[-1] - daily.iloc[-2]) / abs(daily.iloc[-2]) * 100
            if growth >= 5:
                insights.append({
                    "type": "positive",
                    "title": "Revenue is growing",
                    "text": f"Revenue increased approximately {growth:.1f}% in the latest month versus the previous month."
                })
            elif growth <= -5:
                insights.append({
                    "type": "warning",
                    "title": "Revenue needs attention",
                    "text": f"Revenue decreased approximately {abs(growth):.1f}% in the latest month versus the previous month."
                })

    if product_col:
        product_sales = df.groupby(product_col)[sales_col].sum().sort_values(ascending=False)
        if len(product_sales):
            top_product = str(product_sales.index[0])
            share = product_sales.iloc[0] / total_sales * 100 if total_sales else 0
            insights.append({
                "type": "positive",
                "title": "Top product identified",
                "text": f"{top_product} is the strongest product by revenue and contributes about {share:.1f}% of total revenue."
            })
            if len(product_sales) >= 3:
                weak = str(product_sales.index[-1])
                insights.append({
                    "type": "warning",
                    "title": "Low-performing product",
                    "text": f"{weak} is currently the lowest revenue contributor among the detected products. Review its pricing, promotion, or demand."
                })

    if profit_col:
        profit = df[profit_col].sum()
        margin = profit / total_sales * 100 if total_sales else 0
        insights.append({
            "type": "info",
            "title": "Profitability",
            "text": f"Overall profit margin is approximately {margin:.1f}% based on the uploaded data."
        })

    if stock_col and product_col and quantity_col:
        stock_by_product = df.groupby(product_col)[stock_col].last()
        demand = df.groupby(product_col)[quantity_col].sum()
        risks = []
        for product, stock in stock_by_product.items():
            d = float(demand.get(product, 0))
            if d > 0 and float(stock) < d * 0.25:
                risks.append(str(product))
        if risks:
            insights.append({
                "type": "danger",
                "title": "Inventory risk detected",
                "text": f"{len(risks)} product(s) appear to have low stock compared with recent demand."
            })

    if not insights:
        insights.append({
            "type": "info",
            "title": "Dataset processed",
            "text": "The data is ready for exploration. Add date, sales, product, customer, quantity, profit, or stock columns to unlock more analytics."
        })

    return insights[:6]


def analyze(df):
    data = prepare_data(df)
    clean = data["df"]

    sales_col = data["sales_col"]
    date_col = data["date_col"]
    quantity_col = data["quantity_col"]
    product_col = data["product_col"]
    customer_col = data["customer_col"]
    profit_col = data["profit_col"]
    stock_col = data["stock_col"]

    total_sales = clean[sales_col].sum() if sales_col else 0
    total_profit = clean[profit_col].sum() if profit_col else 0
    orders = len(clean)
    customers = clean[customer_col].nunique() if customer_col else 0

    if sales_col and profit_col:
        margin = total_profit / total_sales * 100 if total_sales else 0
    else:
        margin = None

    # Monthly trend
    monthly = []
    if date_col and sales_col and len(clean):
        temp = clean.copy()
        temp["month"] = temp[date_col].dt.to_period("M").astype(str)
        monthly_df = temp.groupby("month")[sales_col].sum().reset_index()
        monthly = [
            {"label": str(row["month"]), "value": money(row[sales_col])}
            for _, row in monthly_df.tail(18).iterrows()
        ]

    # Product performance
    products = []
    if product_col and sales_col:
        p = clean.groupby(product_col)[sales_col].sum().sort_values(ascending=False).head(10)
        products = [{"label": str(k), "value": money(v)} for k, v in p.items()]

    # Customer behavior
    customer_summary = []
    if customer_col and sales_col:
        c = clean.groupby(customer_col)[sales_col].sum().sort_values(ascending=False).head(10)
        customer_summary = [{"label": str(k), "value": money(v)} for k, v in c.items()]

    # Forecast: simple robust linear trend using monthly data
    forecast = []
    if date_col and sales_col and len(monthly) >= 3:
        y = np.array([x["value"] for x in monthly], dtype=float)
        x = np.arange(len(y))
        slope, intercept = np.polyfit(x, y, 1)
        last_period = pd.Period(monthly[-1]["label"], freq="M")
        for i in range(1, 7):
            pred = max(0, slope * (len(y) - 1 + i) + intercept)
            period = last_period + i
            forecast.append({"label": str(period), "value": money(pred)})

    # Customer segmentation
    segments = []
    if customer_col and sales_col:
        cust = clean.groupby(customer_col).agg(
            total_spend=(sales_col, "sum"),
            purchases=(sales_col, "count")
        )
        if len(cust) >= 4:
            X = StandardScaler().fit_transform(cust[["total_spend", "purchases"]])
            n_clusters = min(4, len(cust))
            labels = KMeans(n_clusters=n_clusters, random_state=42, n_init=10).fit_predict(X)
            cust["cluster"] = labels
            cluster_totals = cust.groupby("cluster")["total_spend"].mean().sort_values(ascending=False)
            names = ["High Value", "Regular", "Occasional", "At Risk"]
            mapping = {cluster: names[i] for i, cluster in enumerate(cluster_totals.index)}
            counts = cust["cluster"].map(mapping).value_counts()
            segments = [{"label": str(k), "value": int(v)} for k, v in counts.items()]

    # Inventory insights
    inventory = []
    if product_col and stock_col:
        latest = clean.groupby(product_col).agg(
            stock=(stock_col, "last")
        )
        if quantity_col:
            demand = clean.groupby(product_col)[quantity_col].sum()
            latest["demand"] = demand
            latest["days_estimate"] = np.where(
                latest["demand"] > 0,
                latest["stock"] / (latest["demand"] / max(len(clean), 1)) * 30,
                np.nan
            )
        latest = latest.sort_values("stock").head(10)
        for product, row in latest.iterrows():
            inventory.append({
                "product": str(product),
                "stock": money(row["stock"]),
                "demand": money(row.get("demand", 0)),
                "days_estimate": None if pd.isna(row.get("days_estimate", np.nan)) else round(float(row["days_estimate"]), 1)
            })

    # Data quality
    total_cells = max(clean.shape[0] * clean.shape[1], 1)
    missing_cells = int(clean.isna().sum().sum())
    quality = max(0, round(100 - (missing_cells / total_cells * 100), 1))

    return {
        "success": True,
        "rows": int(clean.shape[0]),
        "columns": int(clean.shape[1]),
        "quality": quality,
        "columns_detected": {
            "date": str(date_col) if date_col else None,
            "sales": str(sales_col) if sales_col else None,
            "quantity": str(quantity_col) if quantity_col else None,
            "product": str(product_col) if product_col else None,
            "customer": str(customer_col) if customer_col else None,
            "profit": str(profit_col) if profit_col else None,
            "stock": str(stock_col) if stock_col else None,
        },
        "kpis": {
            "revenue": money(total_sales),
            "profit": money(total_profit) if profit_col else None,
            "orders": orders,
            "customers": int(customers),
            "margin": round(float(margin), 1) if margin is not None else None,
        },
        "monthly": monthly,
        "products": products,
        "customers": customer_summary,
        "forecast": forecast,
        "segments": segments,
        "inventory": inventory,
        "insights": make_insights(data),
        "warnings": data["warnings"],
    }


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/upload", methods=["POST"])
def upload():
    if "file" not in request.files:
        return jsonify({"success": False, "error": "No file was uploaded."}), 400

    file = request.files["file"]

    if not file.filename:
        return jsonify({"success": False, "error": "Please select a file."}), 400

    if not allowed_file(file.filename):
        return jsonify({
            "success": False,
            "error": "Unsupported file type. Please upload CSV, XLSX, or XLS."
        }), 400

    filename = f"{uuid.uuid4().hex}_{Path(file.filename).name}"
    path = UPLOAD_DIR / filename
    file.save(path)

    try:
        df = read_file(path)
        if df.empty:
            return jsonify({"success": False, "error": "The uploaded file contains no rows."}), 400

        result = analyze(df)
        result["filename"] = file.filename
        return jsonify(result)
    except Exception as exc:
        return jsonify({
            "success": False,
            "error": f"Could not process the file: {str(exc)}"
        }), 500
    finally:
        try:
            path.unlink(missing_ok=True)
        except Exception:
            pass


@app.errorhandler(413)
def too_large(_):
    return jsonify({"success": False, "error": "File is too large. Maximum size is 25 MB."}), 413


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
