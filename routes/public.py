"""Routes publik: Landing page, Toko Partner, Katalog, Harga SaaS, Tentang."""

from math import ceil
from flask import Blueprint, redirect, render_template, request, url_for

from db import bool_val, fetch_all, fetch_one, fetch_val
from helpers import get_platform_setting, parse_json_dict, parse_json_list

public_bp = Blueprint("public", __name__)

_ACTIVE_TENANT_SQL = "(t.status = 'active' OR (t.status = 'trial' AND (t.trial_ends_at IS NULL OR t.trial_ends_at >= CURRENT_TIMESTAMP)))"


@public_bp.route("/")
def index():
    categories = fetch_all(
        f"""
        SELECT MIN(c.id) AS id, MIN(c.name) AS name, c.slug, MIN(c.icon) AS icon,
               COUNT(p.id) AS product_count
        FROM categories c
        JOIN tenants t ON c.tenant_id = t.id AND {_ACTIVE_TENANT_SQL}
        LEFT JOIN products p ON p.category_id = c.id AND p.is_active = :act
        WHERE c.is_active = :act2
        GROUP BY c.slug
        ORDER BY product_count DESC
        LIMIT 6
        """,
        {"act": bool_val(True), "act2": bool_val(True)},
    )
    partner_stores = fetch_all(
        f"""
        SELECT t.*, pl.name AS plan_name,
               (SELECT COUNT(*) FROM products pr WHERE pr.tenant_id = t.id AND pr.is_active = :act) AS product_count
        FROM tenants t
        JOIN plans pl ON t.plan_id = pl.id
        WHERE {_ACTIVE_TENANT_SQL}
        ORDER BY product_count DESC
        LIMIT 3
        """,
        {"act": bool_val(True)},
    )
    featured = fetch_all(
        f"""
        SELECT p.*, c.name AS category_name, c.slug AS category_slug,
               t.name AS tenant_name, t.slug AS tenant_slug
        FROM products p
        JOIN categories c ON p.category_id = c.id
        JOIN tenants t ON p.tenant_id = t.id
        WHERE p.is_active = :act AND p.featured = :feat AND {_ACTIVE_TENANT_SQL}
        LIMIT 6
        """,
        {"act": bool_val(True), "feat": bool_val(True)},
    )
    stats_raw = fetch_one(
        f"""
        SELECT
            (SELECT COUNT(*) FROM tenants t WHERE {_ACTIVE_TENANT_SQL}) AS total_tenants,
            (SELECT COUNT(*) FROM products p JOIN tenants t ON p.tenant_id = t.id WHERE p.is_active = :act AND {_ACTIVE_TENANT_SQL}) AS total_products,
            (SELECT COUNT(*) FROM users WHERE role = 'customer') AS total_customers,
            (SELECT COUNT(*) FROM bookings WHERE status NOT IN ('cancelled','rejected')) AS total_bookings
        """,
        {"act": bool_val(True)},
    )
    stats = {
        "total_tenants": int(stats_raw["total_tenants"] or 0),
        "total_products": int(stats_raw["total_products"] or 0),
        "total_customers": int(stats_raw["total_customers"] or 0),
        "total_bookings": int(stats_raw["total_bookings"] or 0),
    }
    return render_template(
        "public/index.html",
        categories=categories,
        partner_stores=partner_stores,
        featured=featured,
        stats=stats,
    )


@public_bp.route("/stores")
def stores():
    search = request.args.get("search", "").strip()
    btype = request.args.get("type", "").strip()
    where = [_ACTIVE_TENANT_SQL]
    params = {"act": bool_val(True)}
    if search:
        where.append("(LOWER(t.name) LIKE :s1 OR LOWER(t.city) LIKE :s2)")
        params["s1"] = f"%{search.lower()}%"
        params["s2"] = f"%{search.lower()}%"
    if btype in ("camera", "sound_system", "both"):
        where.append("(t.business_type = :bt OR t.business_type = 'both')")
        params["bt"] = btype
    rows = fetch_all(
        f"""
        SELECT t.*, p.name AS plan_name,
               (SELECT COUNT(*) FROM products pr WHERE pr.tenant_id = t.id AND pr.is_active = :act) AS product_count,
               (SELECT COUNT(*) FROM bookings b WHERE b.tenant_id = t.id AND b.status NOT IN ('cancelled','rejected')) AS rental_count
        FROM tenants t
        JOIN plans p ON t.plan_id = p.id
        WHERE {' AND '.join(where)}
        ORDER BY product_count DESC
        """,
        params,
    )
    return render_template("public/stores.html", stores=rows, search=search, btype=btype)


@public_bp.route("/catalog")
def catalog():
    product_id = request.args.get("id", type=int)
    if product_id:
        return redirect(url_for("public.product_detail", product_id=product_id))

    search = request.args.get("search", "").strip()
    category_slug = request.args.get("category", "").strip()
    store_slug = request.args.get("store", "").strip()
    min_price = request.args.get("min_price", type=int) or 0
    max_price = request.args.get("max_price", type=int) or 0
    available = request.args.get("available", "")
    sort = request.args.get("sort", "featured")
    page = max(1, request.args.get("page", type=int) or 1)
    per_page = 12
    offset = (page - 1) * per_page

    active_store = None
    if store_slug:
        active_store = fetch_one(
            f"SELECT * FROM tenants t WHERE t.slug = :s AND {_ACTIVE_TENANT_SQL} LIMIT 1",
            {"s": store_slug},
        )

    where = ["p.is_active = :act", _ACTIVE_TENANT_SQL]
    params = {"act": bool_val(True)}
    if active_store:
        where.append("p.tenant_id = :tid")
        params["tid"] = int(active_store["id"])
    if search:
        where.append("(LOWER(p.name) LIKE :s1 OR LOWER(p.code) LIKE :s2 OR LOWER(c.name) LIKE :s3 OR LOWER(t.name) LIKE :s4)")
        like = f"%{search.lower()}%"
        params.update({"s1": like, "s2": like, "s3": like, "s4": like})
    if category_slug:
        where.append("c.slug = :cat")
        params["cat"] = category_slug
    if min_price > 0:
        where.append("p.price_per_day >= :minp")
        params["minp"] = min_price
    if max_price > 0:
        where.append("p.price_per_day <= :maxp")
        params["maxp"] = max_price
    if available == "1":
        where.append("p.stock > 0")

    order_map = {
        "featured": "p.featured DESC, p.id ASC",
        "price_asc": "p.price_per_day ASC",
        "price_desc": "p.price_per_day DESC",
        "newest": "p.created_at DESC",
        "popular": "rental_count DESC",
    }
    order_by = order_map.get(sort, order_map["featured"])
    where_sql = " AND ".join(where)

    total = int(
        fetch_val(
            f"SELECT COUNT(*) FROM products p JOIN categories c ON p.category_id = c.id JOIN tenants t ON p.tenant_id = t.id WHERE {where_sql}",
            params,
            0,
        )
    )
    pages = max(1, ceil(total / per_page))

    products = fetch_all(
        f"""
        SELECT p.*, c.name AS category_name, c.slug AS category_slug,
               t.name AS tenant_name, t.slug AS tenant_slug,
               (SELECT COUNT(*) FROM booking_details bd JOIN bookings b ON bd.booking_id = b.id
                WHERE bd.product_id = p.id AND b.status NOT IN ('cancelled','rejected')) AS rental_count
        FROM products p
        JOIN categories c ON p.category_id = c.id
        JOIN tenants t ON p.tenant_id = t.id
        WHERE {where_sql}
        ORDER BY {order_by}
        LIMIT {per_page} OFFSET {offset}
        """,
        params,
    )

    if active_store:
        categories = fetch_all(
            "SELECT name, slug FROM categories WHERE tenant_id = :tid AND is_active = :act ORDER BY name",
            {"tid": int(active_store["id"]), "act": bool_val(True)},
        )
    else:
        categories = fetch_all(
            "SELECT MIN(name) AS name, slug FROM categories WHERE is_active = :act GROUP BY slug ORDER BY name",
            {"act": bool_val(True)},
        )

    return render_template(
        "public/catalog.html",
        products=products,
        categories=categories,
        active_store=active_store,
        search=search,
        category_slug=category_slug,
        store_slug=store_slug,
        min_price=min_price,
        max_price=max_price,
        available=available,
        sort=sort,
        page=page,
        pages=pages,
        total=total,
    )


@public_bp.route("/catalog/<int:product_id>")
def product_detail(product_id: int):
    product = fetch_one(
        f"""
        SELECT p.*, c.name AS category_name, c.slug AS category_slug,
               t.name AS tenant_name, t.slug AS tenant_slug, t.city AS tenant_city
        FROM products p
        JOIN categories c ON p.category_id = c.id
        JOIN tenants t ON p.tenant_id = t.id
        WHERE p.id = :id AND p.is_active = :act AND {_ACTIVE_TENANT_SQL}
        LIMIT 1
        """,
        {"id": product_id, "act": bool_val(True)},
    )
    if not product:
        return redirect(url_for("public.catalog"))
    product["ready_stock"] = max(0, int(product["stock"]) - int(product.get("maintenance_stock") or 0))

    related = fetch_all(
        """
        SELECT p.*, c.name AS category_name, c.slug AS category_slug
        FROM products p
        JOIN categories c ON p.category_id = c.id
        WHERE p.tenant_id = :tid AND p.category_id = :cid AND p.id != :id AND p.is_active = :act
        LIMIT 4
        """,
        {"tid": product["tenant_id"], "cid": product["category_id"], "id": product_id, "act": bool_val(True)},
    )
    specs = parse_json_dict(product.get("specifications"))
    from datetime import date
    return render_template(
        "public/product_detail.html",
        product=product,
        related=related,
        specs=specs,
        today=date.today().isoformat(),
    )


@public_bp.route("/pricing")
def pricing():
    plans = fetch_all(
        "SELECT * FROM plans WHERE is_active = :act ORDER BY sort_order ASC",
        {"act": bool_val(True)},
    )
    for pl in plans:
        pl["features"] = parse_json_list(pl.get("features_json"))
    trial_days = int(get_platform_setting("trial_days", "14"))
    return render_template("public/pricing.html", plans=plans, trial_days=trial_days)


@public_bp.route("/about")
def about():
    return render_template("public/about.html")
