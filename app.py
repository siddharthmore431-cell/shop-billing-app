# app.py
"""
Shop Billing Website (single-file)
Requirements: streamlit, pandas, reportlab
Install: pip install streamlit pandas reportlab
Run: streamlit run app.py
"""

import sqlite3
import os
import io
import time
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
import pandas as pd
import streamlit as st

# -----------------------
# Configuration / Setup
# -----------------------
DB_PATH = "data/shop.db"
INVOICE_DIR = "data/invoices"
os.makedirs("data", exist_ok=True)
os.makedirs(INVOICE_DIR, exist_ok=True)

# -----------------------
# Database helpers
# -----------------------
def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    return conn

def init_db():
    conn = get_conn()
    cur = conn.cursor()
    # products table
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            price REAL NOT NULL,
            stock INTEGER NOT NULL,
            category TEXT
        )
        """
    )
    # bills table: store meta and items as CSV-like JSON string for simplicity
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS bills (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bill_id TEXT NOT NULL UNIQUE,
            date TEXT,
            customer TEXT,
            items TEXT,
            subtotal REAL,
            tax REAL,
            total REAL
        )
        """
    )
    conn.commit()
    conn.close()

init_db()

# -----------------------
# Product CRUD
# -----------------------
def add_product(name, price, stock, category=""):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("INSERT INTO products (name, price, stock, category) VALUES (?, ?, ?, ?)",
                    (name.strip(), float(price), int(stock), category.strip()))
        conn.commit()
        return True, "Product added."
    except Exception as e:
        return False, str(e)
    finally:
        conn.close()

def update_product(product_id, name, price, stock, category=""):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("UPDATE products SET name=?, price=?, stock=?, category=? WHERE id=?",
                    (name.strip(), float(price), int(stock), category.strip(), product_id))
        conn.commit()
        return True, "Product updated."
    except Exception as e:
        return False, str(e)
    finally:
        conn.close()

def delete_product(product_id):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("DELETE FROM products WHERE id=?", (product_id,))
        conn.commit()
        return True, "Product deleted."
    except Exception as e:
        return False, str(e)
    finally:
        conn.close()

def list_products_df():
    conn = get_conn()
    df = pd.read_sql_query("SELECT * FROM products ORDER BY id", conn)
    conn.close()
    return df

# -----------------------
# Billing
# -----------------------
def save_bill(bill_id, customer, items_df, subtotal, tax, total):
    # items_df: DataFrame with columns name, price, qty, amount
    items_csv = items_df.to_json(orient="records")  # compact storage
    conn = get_conn(); cur = conn.cursor()
    cur.execute("INSERT INTO bills (bill_id, date, customer, items, subtotal, tax, total) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (bill_id, datetime.now().isoformat(timespec='seconds'), customer, items_csv, subtotal, tax, total))
    conn.commit()
    conn.close()

def list_bills_df():
    conn = get_conn()
    df = pd.read_sql_query("SELECT id, bill_id, date, customer, subtotal, tax, total FROM bills ORDER BY id DESC", conn)
    conn.close()
    return df

def get_bill_by_bill_id(bill_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT * FROM bills WHERE bill_id=?", (bill_id,))
    row = cur.fetchone()
    conn.close()
    return row

# -----------------------
# Invoice PDF generation
# -----------------------
def generate_invoice_pdf(bill_id, customer, items_df, subtotal, tax, total, shop_name="My Shop"):
    """
    Creates a PDF invoice and returns binary bytes.
    items_df must have columns: name, price, qty, amount
    """
    buffer = io.BytesIO()
    p = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    left_margin = 40
    y = height - 60

    # Header
    p.setFont("Helvetica-Bold", 16)
    p.drawString(left_margin, y, shop_name)
    p.setFont("Helvetica", 10)
    p.drawString(left_margin, y - 18, f"Invoice ID: {bill_id}")
    p.drawString(left_margin, y - 34, f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    p.drawRightString(width - left_margin, y - 18, f"Customer: {customer}")

    # Table header
    y -= 70
    p.setFont("Helvetica-Bold", 10)
    p.drawString(left_margin, y, "Item")
    p.drawString(left_margin + 260, y, "Price")
    p.drawString(left_margin + 340, y, "Qty")
    p.drawString(left_margin + 400, y, "Amount")
    p.line(left_margin, y - 4, width - left_margin, y - 4)

    # Items
    p.setFont("Helvetica", 10)
    y -= 18
    for _, row in items_df.iterrows():
        if y < 80:
            p.showPage()
            y = height - 60
        p.drawString(left_margin, y, str(row['name'])[:40])
        p.drawRightString(left_margin + 330, y, f"{row['price']:.2f}")
        p.drawRightString(left_margin + 390, y, f"{int(row['qty'])}")
        p.drawRightString(width - left_margin, y, f"{row['amount']:.2f}")
        y -= 18

    # Totals
    if y < 140:
        p.showPage()
        y = height - 140
    p.line(left_margin, y - 8, width - left_margin, y - 8)
    y -= 26
    p.setFont("Helvetica-Bold", 11)
    p.drawRightString(width - left_margin - 120, y, "Subtotal:")
    p.drawRightString(width - left_margin, y, f"{subtotal:.2f}")
    y -= 18
    p.setFont("Helvetica", 11)
    p.drawRightString(width - left_margin - 120, y, "Tax:")
    p.drawRightString(width - left_margin, y, f"{tax:.2f}")
    y -= 18
    p.setFont("Helvetica-Bold", 12)
    p.drawRightString(width - left_margin - 120, y, "Total:")
    p.drawRightString(width - left_margin, y, f"{total:.2f}")

    # Footer
    p.setFont("Helvetica", 9)
    p.drawString(left_margin, 40, "Thank you for shopping with us!")
    p.save()
    buffer.seek(0)

    # Save to file
    filename = os.path.join(INVOICE_DIR, f"{bill_id}.pdf")
    with open(filename, "wb") as f:
        f.write(buffer.getvalue())

    return buffer.getvalue(), filename

# -----------------------
# Streamlit UI
# -----------------------
st.set_page_config(page_title="Shop Billing", layout="wide")
st.title("Shop Billing - Single File App")

menu = st.sidebar.selectbox("Menu", ["Products", "Generate Bill", "Bills History", "Dashboard"])
conn = get_conn()  # open once for reads where used

if menu == "Products":
    st.header("Product Management")
    col1, col2 = st.columns([2, 3])

    with col1:
        st.subheader("Add / Update Product")
        product_id = st.number_input("Product ID (0 for new)", min_value=0, value=0, step=1)
        name = st.text_input("Name")
        price = st.number_input("Price", min_value=0.0, format="%.2f")
        stock = st.number_input("Stock", min_value=0, value=0, step=1)
        category = st.text_input("Category (optional)")
        if st.button("Save Product"):
            if not name or price <= 0:
                st.error("Provide valid name and price > 0.")
            else:
                if product_id == 0:
                    ok, msg = add_product(name, price, stock, category)
                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)
                else:
                    ok, msg = update_product(int(product_id), name, price, stock, category)
                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)

    with col2:
        st.subheader("Existing Products")
        df = list_products_df()
        if df.empty:
            st.info("No products yet.")
        else:
            st.dataframe(df, use_container_width=True)
            st.markdown("*Delete product*")
            delete_id = st.number_input("ID to delete (enter ID)", min_value=0, step=1)
            if st.button("Delete"):
                if delete_id <= 0:
                    st.error("Enter valid product ID.")
                else:
                    ok, msg = delete_product(int(delete_id))
                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)

elif menu == "Generate Bill":
    st.header("Generate Bill")
    products_df = list_products_df()
    if products_df.empty:
        st.info("No products available. Add products from Products menu.")
    else:
        # cart items: stored in session_state for interactivity
        if "cart" not in st.session_state:
            st.session_state.cart = []

        col1, col2 = st.columns([3, 2])
        with col1:
            st.subheader("Select product to add to cart")
            sel = st.selectbox("Choose product", products_df["id"].astype(str) + " | " + products_df["name"])
            sel_id = int(sel.split(" | ")[0])
            prod_row = products_df[products_df["id"] == sel_id].iloc[0]
            qty = st.number_input("Quantity", min_value=1, max_value=int(prod_row["stock"]), value=1)
            if st.button("Add to Cart"):
                # append dict
                st.session_state.cart.append({
                    "id": int(prod_row["id"]),
                    "name": prod_row["name"],
                    "price": float(prod_row["price"]),
                    "qty": int(qty),
                    "amount": round(float(prod_row["price"]) * int(qty), 2)
                })
                st.success("Added to cart.")

        with col2:
            st.subheader("Cart")
            if st.session_state.cart:
                cart_df = pd.DataFrame(st.session_state.cart)
                st.table(cart_df[["name", "price", "qty", "amount"]])
                if st.button("Clear Cart"):
                    st.session_state.cart = []
            else:
                st.info("Cart is empty.")

        st.markdown("---")
        if st.session_state.get("cart"):
            cart_df = pd.DataFrame(st.session_state.cart)
            subtotal = float(cart_df["amount"].sum())
            tax_rate = st.number_input("Tax rate (%)", min_value=0.0, value=5.0, format="%.2f")
            tax = round(subtotal * (tax_rate / 100.0), 2)
            total = round(subtotal + tax, 2)
            st.write(f"Subtotal: {subtotal:.2f}")
            st.write(f"Tax ({tax_rate}%): {tax:.2f}")
            st.write(f"Total: {total:.2f}")

            customer = st.text_input("Customer name (optional)", value="Walk-in")
            if st.button("Finalize & Generate Invoice"):
                # create unique bill id
                bill_id = f"INV{int(time.time())}"
                # save bill
                save_bill(bill_id, customer, cart_df[["name", "price", "qty", "amount"]], subtotal, tax, total)
                # reduce stock
                conn = get_conn(); cur = conn.cursor()
                for item in st.session_state.cart:
                    cur.execute("UPDATE products SET stock = stock - ? WHERE id = ?", (item["qty"], item["id"]))
                conn.commit(); conn.close()
                # generate invoice PDF
                pdf_bytes, filename = generate_invoice_pdf(bill_id, customer, cart_df[["name", "price", "qty", "amount"]], subtotal, tax, total, shop_name="My Shop")
                st.success(f"Bill saved as {bill_id}. PDF generated.")
                st.download_button(label="Download Invoice PDF", data=pdf_bytes, file_name=f"{bill_id}.pdf", mime="application/pdf")
                # clear cart
                st.session_state.cart = []

elif menu == "Bills History":
    st.header("Bills History")
    bills_df = list_bills_df()
    if bills_df.empty:
        st.info("No bills yet.")
    else:
        st.dataframe(bills_df, use_container_width=True)
        selected = st.text_input("Enter Bill ID to view (e.g. INV123456789)")
        if st.button("View Bill"):
            row = get_bill_by_bill_id(selected.strip())
            if not row:
                st.error("Bill ID not found.")
            else:
                _, _id, bill_id, date, customer, items_json, subtotal, tax, total = row
                st.write("*Invoice*")
                st.write(f"Bill ID: {bill_id}")
                st.write(f"Date: {date}")
                st.write(f"Customer: {customer}")
                items = pd.read_json(items_json)
                st.table(items)
                st.write(f"Subtotal: {subtotal:.2f}, Tax: {tax:.2f}, Total: {total:.2f}")
                # allow download invoice if exists
                pdf_path = os.path.join(INVOICE_DIR, f"{bill_id}.pdf")
                if os.path.exists(pdf_path):
                    with open(pdf_path, "rb") as f:
                        st.download_button("Download Invoice PDF", f, file_name=f"{bill_id}.pdf", mime="application/pdf")
                else:
                    # regenerate and offer download
                    pdf_bytes, filename = generate_invoice_pdf(bill_id, customer, items, subtotal, tax, total, shop_name="My Shop")
                    st.download_button("Download Regenerated PDF", data=pdf_bytes, file_name=f"{bill_id}.pdf", mime="application/pdf")

elif menu == "Dashboard":
    st.header("Dashboard")
    p_df = list_products_df()
    b_df = list_bills_df()
    col1, col2 = st.columns(2)
    with col1:
        st.metric("Number of Products", len(p_df))
        st.metric("Total Bills", len(b_df))
        total_sales = float(b_df["total"].sum()) if not b_df.empty else 0.0
        st.metric("Total Sales", f"₹{total_sales:.2f}")
    with col2:
        st.subheader("Top selling items (by qty)")
        # compute from bills items
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT items FROM bills")
        rows = cur.fetchall()
        conn.close()
        sales = {}
        for (items_json,) in rows:
            items = pd.read_json(items_json)
            for _, r in items.iterrows():
                name = r["name"]
                qty = int(r["qty"])
                sales[name] = sales.get(name, 0) + qty
        if sales:
            sales_df = pd.DataFrame(list(sales.items()), columns=["name", "qty"]).sort_values("qty", ascending=False).head(10).reset_index(drop=True)
            st.table(sales_df)
            st.bar_chart(sales_df.set_index("name")["qty"])
        else:
            st.info("No sales data yet.")

# -----------------------
# Footer / small instructions
# -----------------------
st.markdown("---")
st.caption("Single-file Streamlit Shop Billing app • Minimal dependencies • Data stored in data/shop.db and invoices in data/invoices/")
