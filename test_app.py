import csv
import os
import pytest
import tempfile
import shutil

# ── fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture()
def app_with_tmpdir(tmp_path):
    """Stand up a fresh app pointed at a temp directory with seed data."""
    import app as flask_app

    inv = tmp_path / "inventory.csv"
    sup = tmp_path / "suppliers.csv"

    inv.write_text(
        "ID,Item Name,Category,Quantity,Unit Price,Last Updated,Min Stock Level,Supplier\n"
        "1,Widget A,Tools,50,9.99,2026-04-30,20,SupplierOne\n"
        "2,Gadget B,Electronics,5,49.99,2026-04-30,10,SupplierTwo\n"
        "3,Old Item,Tools,100,1.00,2026-04-30,0,\n"
    )
    sup.write_text(
        "Supplier Name,Contact Person,Phone,Email\n"
        "SupplierOne,Alice,+1-555-0001,alice@one.com\n"
        "SupplierTwo,Bob,+1-555-0002,bob@two.com\n"
    )

    flask_app.CSV_FILE = str(inv)
    flask_app.SUPPLIERS_FILE = str(sup)
    flask_app.app.config["TESTING"] = True
    flask_app.app.config["WTF_CSRF_ENABLED"] = False

    with flask_app.app.test_client() as client:
        yield client, flask_app, str(inv), str(sup)


# ── inventory index ───────────────────────────────────────────────────────────

def test_index_loads(app_with_tmpdir):
    client, *_ = app_with_tmpdir
    r = client.get("/")
    assert r.status_code == 200
    assert b"Widget A" in r.data
    assert b"Gadget B" in r.data


def test_index_shows_supplier_column(app_with_tmpdir):
    client, *_ = app_with_tmpdir
    r = client.get("/")
    assert b"SupplierOne" in r.data
    assert b"SupplierTwo" in r.data


def test_low_stock_filter(app_with_tmpdir):
    client, *_ = app_with_tmpdir
    r = client.get("/?low_stock=1")
    assert r.status_code == 200
    # Gadget B: qty=5, min=10 → low
    assert b"Gadget B" in r.data
    # Widget A: qty=50, min=20 → ok
    assert b"Widget A" not in r.data


def test_supplier_filter(app_with_tmpdir):
    client, *_ = app_with_tmpdir
    r = client.get("/?supplier=SupplierOne")
    assert r.status_code == 200
    assert b"Widget A" in r.data
    assert b"Gadget B" not in r.data


def test_search_by_supplier_name(app_with_tmpdir):
    client, *_ = app_with_tmpdir
    r = client.get("/?search=suppliertwo")
    assert r.status_code == 200
    assert b"Gadget B" in r.data
    assert b"Widget A" not in r.data


# ── add item ──────────────────────────────────────────────────────────────────

def test_add_item_with_supplier(app_with_tmpdir):
    client, flask_app, inv_path, _ = app_with_tmpdir
    r = client.post("/add", data={
        "name": "New Gizmo",
        "category": "Tools",
        "quantity": "20",
        "unit_price": "14.99",
        "min_stock": "5",
        "supplier": "SupplierOne",
    }, follow_redirects=True)
    assert r.status_code == 200
    items = flask_app.read_inventory()
    new = next((i for i in items if i["Item Name"] == "New Gizmo"), None)
    assert new is not None
    assert new["Supplier"] == "SupplierOne"
    assert new["Min Stock Level"] == "5"


def test_add_item_no_supplier(app_with_tmpdir):
    client, flask_app, *_ = app_with_tmpdir
    r = client.post("/add", data={
        "name": "Plain Item",
        "category": "Tools",
        "quantity": "3",
        "unit_price": "2.50",
        "min_stock": "0",
        "supplier": "",
    }, follow_redirects=True)
    assert r.status_code == 200
    items = flask_app.read_inventory()
    new = next((i for i in items if i["Item Name"] == "Plain Item"), None)
    assert new is not None
    assert new["Supplier"] == ""


def test_add_item_missing_name_shows_error(app_with_tmpdir):
    client, *_ = app_with_tmpdir
    r = client.post("/add", data={
        "name": "", "category": "Tools",
        "quantity": "1", "unit_price": "1.00", "min_stock": "0",
    })
    assert r.status_code == 200
    assert b"required" in r.data.lower()


# ── edit item ─────────────────────────────────────────────────────────────────

def test_edit_item_changes_supplier(app_with_tmpdir):
    client, flask_app, *_ = app_with_tmpdir
    r = client.post("/edit/1", data={
        "name": "Widget A",
        "category": "Tools",
        "quantity": "50",
        "unit_price": "9.99",
        "min_stock": "20",
        "supplier": "SupplierTwo",
    }, follow_redirects=True)
    assert r.status_code == 200
    items = flask_app.read_inventory()
    item = next(i for i in items if int(i["ID"]) == 1)
    assert item["Supplier"] == "SupplierTwo"


def test_edit_item_not_found(app_with_tmpdir):
    client, *_ = app_with_tmpdir
    r = client.get("/edit/999", follow_redirects=True)
    assert r.status_code == 200
    assert b"not found" in r.data.lower()


# ── delete item ───────────────────────────────────────────────────────────────

def test_delete_item(app_with_tmpdir):
    client, flask_app, *_ = app_with_tmpdir
    r = client.post("/delete/1", follow_redirects=True)
    assert r.status_code == 200
    items = flask_app.read_inventory()
    assert not any(int(i["ID"]) == 1 for i in items)


# ── suppliers page ────────────────────────────────────────────────────────────

def test_suppliers_page_loads(app_with_tmpdir):
    client, *_ = app_with_tmpdir
    r = client.get("/suppliers")
    assert r.status_code == 200
    assert b"SupplierOne" in r.data
    assert b"SupplierTwo" in r.data
    assert b"Alice" in r.data


def test_suppliers_page_shows_item_count(app_with_tmpdir):
    client, *_ = app_with_tmpdir
    r = client.get("/suppliers")
    # SupplierOne has 1 item (Widget A), SupplierTwo has 1 (Gadget B)
    assert b"1 inventory item" in r.data


# ── add supplier ──────────────────────────────────────────────────────────────

def test_add_supplier(app_with_tmpdir):
    client, flask_app, _, sup_path = app_with_tmpdir
    r = client.post("/suppliers/add", data={
        "name": "NewVendor",
        "contact": "Dave",
        "phone": "+1-555-9999",
        "email": "dave@newvendor.com",
    }, follow_redirects=True)
    assert r.status_code == 200
    sups = flask_app.read_suppliers()
    assert any(s["Supplier Name"] == "NewVendor" for s in sups)


def test_add_duplicate_supplier_blocked(app_with_tmpdir):
    client, flask_app, _, sup_path = app_with_tmpdir
    r = client.post("/suppliers/add", data={
        "name": "SupplierOne",
        "contact": "Duplicate",
        "phone": "",
        "email": "",
    })
    assert r.status_code == 200
    assert b"already exists" in r.data


def test_add_supplier_missing_name(app_with_tmpdir):
    client, *_ = app_with_tmpdir
    r = client.post("/suppliers/add", data={
        "name": "", "contact": "", "phone": "", "email": "",
    })
    assert r.status_code == 200
    assert b"required" in r.data.lower()


# ── delete supplier ───────────────────────────────────────────────────────────

def test_delete_supplier_unlinks_inventory(app_with_tmpdir):
    client, flask_app, *_ = app_with_tmpdir
    r = client.post("/suppliers/delete/SupplierOne", follow_redirects=True)
    assert r.status_code == 200
    # Supplier removed
    sups = flask_app.read_suppliers()
    assert not any(s["Supplier Name"] == "SupplierOne" for s in sups)
    # Inventory items unlinked
    items = flask_app.read_inventory()
    item = next(i for i in items if i["Item Name"] == "Widget A")
    assert item["Supplier"] == ""


def test_delete_nonexistent_supplier(app_with_tmpdir):
    client, *_ = app_with_tmpdir
    r = client.post("/suppliers/delete/Ghost Corp", follow_redirects=True)
    assert r.status_code == 200
    assert b"not found" in r.data.lower()


# ── API ───────────────────────────────────────────────────────────────────────

def test_api_items_includes_supplier(app_with_tmpdir):
    client, *_ = app_with_tmpdir
    r = client.get("/api/items")
    assert r.status_code == 200
    data = r.get_json()
    assert isinstance(data, list)
    assert "Supplier" in data[0]


def test_api_suppliers(app_with_tmpdir):
    client, *_ = app_with_tmpdir
    r = client.get("/api/suppliers")
    assert r.status_code == 200
    data = r.get_json()
    assert isinstance(data, list)
    assert any(s["Supplier Name"] == "SupplierOne" for s in data)


# ── helper unit tests ─────────────────────────────────────────────────────────

def test_is_low_stock():
    import app as flask_app
    assert flask_app.is_low_stock({"Quantity": "5", "Min Stock Level": "10"}) is True
    assert flask_app.is_low_stock({"Quantity": "10", "Min Stock Level": "10"}) is False
    assert flask_app.is_low_stock({"Quantity": "15", "Min Stock Level": "10"}) is False
    assert flask_app.is_low_stock({"Quantity": "bad", "Min Stock Level": "10"}) is False


def test_next_id_empty():
    import app as flask_app
    assert flask_app.next_id([]) == 1


def test_next_id_non_empty():
    import app as flask_app
    items = [{"ID": "3"}, {"ID": "7"}, {"ID": "1"}]
    assert flask_app.next_id(items) == 8
