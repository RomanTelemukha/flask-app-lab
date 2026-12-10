from flask import jsonify, request
from flask_login import current_user
from sqlalchemy import or_
from app import db
from app.products.models import Product
from app.shop.models import WishlistItem, Order
from app.shop.services import add_to_cart, update_cart_item, remove_from_cart
from app.utils.decorators import admin_required
from app.utils.email import send_order_status_email, ORDER_STATUS_LABELS
from . import api_bp


def serialize_product(product):
    return {
        "id": product.id,
        "name": product.name,
        "description": product.description,
        "price": product.price,
        "stock": product.stock,
        "in_stock": product.in_stock,
        "image": product.image,
        "category_id": product.category_id,
        "category": product.category.name if product.category else None,
        "avg_rating": product.avg_rating,
        "review_count": product.review_count
    }


@api_bp.route("/products", methods=["GET"])
def get_products():
    q = request.args.get("q", "").strip()
    category_id = request.args.get("category_id", type=int)
    sort = request.args.get("sort", "newest")
    page = request.args.get("page", 1, type=int)
    per_page = min(request.args.get("per_page", 6, type=int), 50)

    stmt = db.select(Product).where(Product.active == True)
    if q:
        stmt = stmt.where(or_(Product.name.ilike(f"%{q}%"), Product.description.ilike(f"%{q}%")))
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)

    if sort == "price_asc":
        stmt = stmt.order_by(Product.price.asc())
    elif sort == "price_desc":
        stmt = stmt.order_by(Product.price.desc())
    elif sort == "name_asc":
        stmt = stmt.order_by(Product.name.asc())
    else:
        stmt = stmt.order_by(Product.created_at.desc(), Product.id.desc())

    pagination = db.paginate(stmt, page=page, per_page=per_page, error_out=False)
    return jsonify({
        "items": [serialize_product(p) for p in pagination.items],
        "total": pagination.total,
        "page": pagination.page,
        "pages": pagination.pages
    }), 200


@api_bp.route("/products/<int:product_id>", methods=["GET"])
def get_product(product_id):
    product = db.session.get(Product, product_id)
    if not product or not product.active:
        return jsonify({"error": "Product not found"}), 404
    data = serialize_product(product)
    data["reviews"] = [
        {
            "id": r.id,
            "username": r.user.username,
            "rating": r.rating,
            "comment": r.comment,
            "created_at": r.created_at.isoformat() if r.created_at else None
        }
        for r in product.reviews
    ]
    return jsonify(data), 200


@api_bp.route("/cart/add", methods=["POST"])
def api_cart_add():
    payload = request.get_json(silent=True) or {}
    product_id = payload.get("product_id")
    quantity = int(payload.get("quantity", 1))
    if not product_id:
        return jsonify({"ok": False, "message": "Не вказано товар."}), 400
    ok, msg, item_qty, cart_count, cart_total = add_to_cart(int(product_id), quantity)
    status_code = 200 if ok else 400
    return jsonify({
        "ok": ok,
        "message": msg,
        "item_qty": item_qty,
        "cart_count": cart_count,
        "cart_total": cart_total
    }), status_code


@api_bp.route("/cart/update/<int:product_id>", methods=["PATCH"])
def api_cart_update(product_id):
    payload = request.get_json(silent=True) or {}
    if "quantity" not in payload:
        return jsonify({"ok": False, "message": "Вкажіть кількість."}), 400
    quantity = int(payload["quantity"])
    ok, msg, item_subtotal, cart_count, cart_total = update_cart_item(product_id, quantity)
    status_code = 200 if ok else 400
    return jsonify({
        "ok": ok,
        "message": msg,
        "item_subtotal": item_subtotal,
        "cart_count": cart_count,
        "cart_total": cart_total
    }), status_code


@api_bp.route("/cart/remove/<int:product_id>", methods=["DELETE"])
def api_cart_remove(product_id):
    ok, msg, item_subtotal, cart_count, cart_total = remove_from_cart(product_id)
    return jsonify({
        "ok": ok,
        "message": msg,
        "item_subtotal": item_subtotal,
        "cart_count": cart_count,
        "cart_total": cart_total
    }), 200


@api_bp.route("/wishlist/toggle/<int:product_id>", methods=["POST"])
def api_wishlist_toggle(product_id):
    if not current_user.is_authenticated:
        return jsonify({"ok": False, "message": "Увійдіть, щоб додавати товари до обраного."}), 401
    product = db.session.get(Product, product_id)
    if not product or not product.active:
        return jsonify({"ok": False, "message": "Товар не знайдено."}), 404

    existing = WishlistItem.query.filter_by(user_id=current_user.id, product_id=product.id).first()
    if existing:
        db.session.delete(existing)
        db.session.commit()
        in_wishlist = False
        msg = f"«{product.name}» видалено з обраного."
    else:
        db.session.add(WishlistItem(user_id=current_user.id, product_id=product.id))
        db.session.commit()
        in_wishlist = True
        msg = f"«{product.name}» додано до обраного!"

    wishlist_count = WishlistItem.query.filter_by(user_id=current_user.id).count()
    return jsonify({
        "ok": True,
        "in_wishlist": in_wishlist,
        "wishlist_count": wishlist_count,
        "message": msg
    }), 200


@api_bp.route("/admin/orders/<int:order_id>/status", methods=["PATCH"])
@admin_required
def api_admin_order_status(order_id):
    order = db.session.get(Order, order_id)
    if not order:
        return jsonify({"ok": False, "message": "Замовлення не знайдено."}), 404
    payload = request.get_json(silent=True) or {}
    new_status = payload.get("status", "")
    if new_status not in ORDER_STATUS_LABELS:
        return jsonify({"ok": False, "message": "Некоректний статус."}), 400

    old_status = order.status
    if old_status != new_status:
        if new_status == "cancelled" and old_status != "cancelled":
            for item in order.items:
                if item.product:
                    item.product.stock += item.quantity
        elif old_status == "cancelled" and new_status != "cancelled":
            for item in order.items:
                if item.product and item.product.stock < item.quantity:
                    return jsonify({"ok": False, "message": f"Недостатньо залишку товару «{item.product_name}»."}), 400
            for item in order.items:
                if item.product:
                    item.product.stock -= item.quantity
        order.status = new_status
        db.session.commit()
        send_order_status_email(order, old_status)

    return jsonify({
        "ok": True,
        "status": order.status,
        "status_label": ORDER_STATUS_LABELS[order.status]
    }), 200
