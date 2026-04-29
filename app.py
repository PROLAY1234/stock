import csv
import os
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify

app = Flask(__name__)
app.secret_key = "stock_mgmt_secret_2026"

BASE_DIR = os.path.dirname(__file__)
CSV_FILE = os.path.join(BASE_DIR, "inventory.csv")
SUPPLIERS_FILE = os.path.join(BASE_DIR, "suppliers.csv")

INV_FIELDS = [
    "ID", "Item Name", "Category", "Quantity",
    "Unit Price", "Last Updated", "Min Stock Level", "Supplier",
]
SUP_FIELDS = ["Supplier Name", "Contact Person", "Phone", "Email"]


# ── helpers ──────────────────────────────────────────────────────────────────

def read_inventory():
    if not os.path.exists(CSV_FILE):
        return []
    with open(CSV_FILE, newline="", encoding="utf-8") as f:
        rows = []
        for row in csv.DictReader(f):
            row.setdefault("Min Stock Level", "0")
            if not row["Min Stock Level"]:
                row["Min Stock Level"] = "0"
            row.setdefault("Supplier", "")
            rows.append(row)
        return rows


def write_inventory(items):
    with open(CSV_FILE, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=INV_FIELDS)
        w.writeheader()
        w.writerows(items)


def read_suppliers():
    if not os.path.exists(SUPPLIERS_FILE):
        return []
    with open(SUPPLIERS_FILE, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_suppliers(suppliers):
    with open(SUPPLIERS_FILE, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SUP_FIELDS)
        w.writeheader()
        w.writerows(suppliers)


def next_id(items):
    if not items:
        return 1
    return max(int(item["ID"]) for item in items) + 1


def is_low_stock(item):
    try:
        return int(item["Quantity"]) < int(item["Min Stock Level"])
    except (ValueError, KeyError):
        return False


# ── inventory routes ──────────────────────────────────────────────────────────

@app.route("/")
def index():
    all_items = read_inventory()
    search = request.args.get("search", "").strip().lower()
    category_filter = request.args.get("category", "").strip()
    supplier_filter = request.args.get("supplier", "").strip()
    low_filter = request.args.get("low_stock", "").strip()

    categories = sorted(set(i["Category"] for i in all_items))
    supplier_names = [s["Supplier Name"] for s in read_suppliers()]

    items = all_items
    if search:
        items = [i for i in items if
                 search in i["Item Name"].lower() or
                 search in i["Category"].lower() or
                 search in i["Supplier"].lower()]
    if category_filter:
        items = [i for i in items if i["Category"] == category_filter]
    if supplier_filter:
        items = [i for i in items if i["Supplier"] == supplier_filter]
    if low_filter == "1":
        items = [i for i in items if is_low_stock(i)]

    low_stock_count = sum(1 for i in all_items if is_low_stock(i))
    total_value = sum(float(i["Unit Price"]) * int(i["Quantity"]) for i in all_items)

    return render_template(
        "index.html",
        items=items,
        categories=categories,
        supplier_names=supplier_names,
        search=search,
        category_filter=category_filter,
        supplier_filter=supplier_filter,
        low_filter=low_filter,
        total_items=len(all_items),
        low_stock_count=low_stock_count,
        total_value=total_value,
        is_low_stock=is_low_stock,
    )


@app.route("/add", methods=["GET", "POST"])
def add_item():
    categories = sorted(set(i["Category"] for i in read_inventory()))
    suppliers = read_suppliers()

    if request.method == "POST":
        items = read_inventory()
        name = request.form.get("name", "").strip()
        category = request.form.get("category", "").strip()
        new_category = request.form.get("new_category", "").strip()
        quantity = request.form.get("quantity", "0").strip()
        unit_price = request.form.get("unit_price", "0").strip()
        min_stock = request.form.get("min_stock", "0").strip()
        supplier = request.form.get("supplier", "").strip()

        if not name:
            flash("Item name is required.", "danger")
            return render_template("add_item.html", categories=categories, suppliers=suppliers)

        final_category = new_category if new_category else category
        if not final_category:
            flash("Category is required.", "danger")
            return render_template("add_item.html", categories=categories, suppliers=suppliers)

        try:
            qty = int(quantity)
            price = float(unit_price)
            min_lvl = int(min_stock)
        except ValueError:
            flash("Quantity and Min Stock Level must be whole numbers; Unit Price must be a number.", "danger")
            return render_template("add_item.html", categories=categories, suppliers=suppliers)

        new_item = {
            "ID": str(next_id(items)),
            "Item Name": name,
            "Category": final_category,
            "Quantity": str(qty),
            "Unit Price": f"{price:.2f}",
            "Last Updated": datetime.now().strftime("%Y-%m-%d"),
            "Min Stock Level": str(min_lvl),
            "Supplier": supplier,
        }
        items.append(new_item)
        write_inventory(items)
        flash(f"'{name}' added successfully!", "success")
        return redirect(url_for("index"))

    return render_template("add_item.html", categories=categories, suppliers=suppliers)


@app.route("/edit/<int:item_id>", methods=["GET", "POST"])
def edit_item(item_id):
    items = read_inventory()
    item = next((i for i in items if int(i["ID"]) == item_id), None)
    if not item:
        flash("Item not found.", "danger")
        return redirect(url_for("index"))

    categories = sorted(set(i["Category"] for i in items))
    suppliers = read_suppliers()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        category = request.form.get("category", "").strip()
        new_category = request.form.get("new_category", "").strip()
        quantity = request.form.get("quantity", "0").strip()
        unit_price = request.form.get("unit_price", "0").strip()
        min_stock = request.form.get("min_stock", "0").strip()
        supplier = request.form.get("supplier", "").strip()

        if not name:
            flash("Item name is required.", "danger")
            return render_template("edit_item.html", item=item, categories=categories, suppliers=suppliers)

        final_category = new_category if new_category else category
        if not final_category:
            flash("Category is required.", "danger")
            return render_template("edit_item.html", item=item, categories=categories, suppliers=suppliers)

        try:
            qty = int(quantity)
            price = float(unit_price)
            min_lvl = int(min_stock)
        except ValueError:
            flash("Quantity and Min Stock Level must be whole numbers; Unit Price must be a number.", "danger")
            return render_template("edit_item.html", item=item, categories=categories, suppliers=suppliers)

        for i in items:
            if int(i["ID"]) == item_id:
                i["Item Name"] = name
                i["Category"] = final_category
                i["Quantity"] = str(qty)
                i["Unit Price"] = f"{price:.2f}"
                i["Last Updated"] = datetime.now().strftime("%Y-%m-%d")
                i["Min Stock Level"] = str(min_lvl)
                i["Supplier"] = supplier
                break

        write_inventory(items)
        flash(f"'{name}' updated successfully!", "success")
        return redirect(url_for("index"))

    return render_template("edit_item.html", item=item, categories=categories, suppliers=suppliers)


@app.route("/delete/<int:item_id>", methods=["POST"])
def delete_item(item_id):
    items = read_inventory()
    item = next((i for i in items if int(i["ID"]) == item_id), None)
    if item:
        items = [i for i in items if int(i["ID"]) != item_id]
        write_inventory(items)
        flash(f"'{item['Item Name']}' deleted.", "warning")
    else:
        flash("Item not found.", "danger")
    return redirect(url_for("index"))


# ── supplier routes ───────────────────────────────────────────────────────────

@app.route("/suppliers")
def suppliers():
    sup_list = read_suppliers()
    all_items = read_inventory()
    # count how many items each supplier provides
    counts = {}
    for item in all_items:
        s = item.get("Supplier", "")
        if s:
            counts[s] = counts.get(s, 0) + 1
    return render_template("suppliers.html", suppliers=sup_list, item_counts=counts)


@app.route("/suppliers/add", methods=["GET", "POST"])
def add_supplier():
    if request.method == "POST":
        sup_list = read_suppliers()
        name = request.form.get("name", "").strip()
        contact = request.form.get("contact", "").strip()
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip()

        if not name:
            flash("Supplier name is required.", "danger")
            return render_template("add_supplier.html")

        if any(s["Supplier Name"].lower() == name.lower() for s in sup_list):
            flash(f"A supplier named '{name}' already exists.", "danger")
            return render_template("add_supplier.html")

        sup_list.append({
            "Supplier Name": name,
            "Contact Person": contact,
            "Phone": phone,
            "Email": email,
        })
        write_suppliers(sup_list)
        flash(f"Supplier '{name}' added.", "success")
        return redirect(url_for("suppliers"))

    return render_template("add_supplier.html")


@app.route("/suppliers/delete/<path:supplier_name>", methods=["POST"])
def delete_supplier(supplier_name):
    sup_list = read_suppliers()
    match = next((s for s in sup_list if s["Supplier Name"] == supplier_name), None)
    if not match:
        flash("Supplier not found.", "danger")
        return redirect(url_for("suppliers"))

    # Unlink from inventory items
    items = read_inventory()
    for item in items:
        if item.get("Supplier") == supplier_name:
            item["Supplier"] = ""
    write_inventory(items)

    sup_list = [s for s in sup_list if s["Supplier Name"] != supplier_name]
    write_suppliers(sup_list)
    flash(f"Supplier '{supplier_name}' deleted and unlinked from inventory.", "warning")
    return redirect(url_for("suppliers"))


# ── API ───────────────────────────────────────────────────────────────────────

@app.route("/api/items")
def api_items():
    return jsonify(read_inventory())


@app.route("/api/suppliers")
def api_suppliers():
    return jsonify(read_suppliers())


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5050, debug=False)
