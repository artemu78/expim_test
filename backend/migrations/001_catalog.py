from yoyo import step

steps = [
    step("CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT NOT NULL CHECK(length(trim(name)) > 0))", "DROP TABLE products"),
    step("CREATE TABLE warehouses (id INTEGER PRIMARY KEY, name TEXT NOT NULL CHECK(length(trim(name)) > 0))", "DROP TABLE warehouses"),
    step("CREATE TABLE marketplaces (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL)", "DROP TABLE marketplaces"),
    step("""CREATE TABLE product_marketplace_mappings (
        id INTEGER PRIMARY KEY,
        product_id INTEGER NOT NULL REFERENCES products(id),
        marketplace_id INTEGER NOT NULL REFERENCES marketplaces(id),
        external_product_id TEXT NOT NULL CHECK(length(trim(external_product_id)) > 0),
        UNIQUE(product_id, marketplace_id),
        UNIQUE(marketplace_id, external_product_id)
    )""", "DROP TABLE product_marketplace_mappings"),
    step("INSERT INTO marketplaces (code, name) VALUES ('ozon', 'Ozon'), ('wb', 'Wildberries')", "DELETE FROM marketplaces"),
]
