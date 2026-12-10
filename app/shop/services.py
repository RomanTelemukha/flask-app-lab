from flask import session
from flask_login import current_user
from app import db
from app.products.models import Product
from .models import CartItem


def get_cart_data():
    items = []
    total = 0.0
    total_qty = 0

    if current_user.is_authenticated:
        cart_rows = CartItem.query.filter_by(user_id=current_user.id).all()
        for row in cart_rows:
            if row.product and row.product.active:
                subtotal = round(row.product.price * row.quantity, 2)
                items.append({
                    "product": row.product,
                    "quantity": row.quantity,
                    "subtotal": subtotal
                })
                total += subtotal
                total_qty += row.quantity
    else:
        raw_cart = session.get("cart", {})
        if raw_cart:
            product_ids = [int(pid) for pid in raw_cart.keys() if str(pid).isdigit()]
            products = {p.id: p for p in Product.query.filter(Product.id.in_(product_ids), Product.active == True).all()}
            for pid_str, qty in raw_cart.items():
                if not str(pid_str).isdigit():
                    continue
                product = products.get(int(pid_str))
                if product and qty > 0:
                    subtotal = round(product.price * qty, 2)
                    items.append({
                        "product": product,
                        "quantity": qty,
                        "subtotal": subtotal
                    })
                    total += subtotal
                    total_qty += qty

    return items, round(total, 2), total_qty


def get_cart_count():
    if current_user.is_authenticated:
        rows = CartItem.query.filter_by(user_id=current_user.id).all()
        return sum(r.quantity for r in rows if r.product and r.product.active)
    raw_cart = session.get("cart", {})
    return sum(int(qty) for qty in raw_cart.values() if int(qty) > 0)


def add_to_cart(product_id, quantity=1):
    product = db.session.get(Product, product_id)
    if not product or not product.active:
        return False, "Товар не знайдено або він недоступний.", 0, get_cart_count(), 0.0

    if quantity < 1:
        return False, "Кількість повинна бути не менше 1.", 0, get_cart_count(), 0.0

    if product.stock <= 0:
        return False, "Товар відсутній на складі.", 0, get_cart_count(), 0.0

    if current_user.is_authenticated:
        item = CartItem.query.filter_by(user_id=current_user.id, product_id=product.id).first()
        current_qty = item.quantity if item else 0
        new_qty = current_qty + quantity
        if new_qty > product.stock:
            return False, f"На складі доступно лише {product.stock} шт.", current_qty, get_cart_count(), get_cart_data()[1]
        if item:
            item.quantity = new_qty
        else:
            item = CartItem(user_id=current_user.id, product_id=product.id, quantity=new_qty)
            db.session.add(item)
        db.session.commit()
        _, total, count = get_cart_data()
        return True, f"«{product.name}» додано до кошика.", new_qty, count, total
    else:
        raw_cart = dict(session.get("cart", {}))
        key = str(product.id)
        current_qty = int(raw_cart.get(key, 0))
        new_qty = current_qty + quantity
        if new_qty > product.stock:
            return False, f"На складі доступно лише {product.stock} шт.", current_qty, get_cart_count(), get_cart_data()[1]
        raw_cart[key] = new_qty
        session["cart"] = raw_cart
        session.modified = True
        _, total, count = get_cart_data()
        return True, f"«{product.name}» додано до кошика.", new_qty, count, total


def update_cart_item(product_id, quantity):
    product = db.session.get(Product, product_id)
    if not product:
        return False, "Товар не знайдено.", 0.0, get_cart_count(), get_cart_data()[1]

    if quantity <= 0:
        return remove_from_cart(product_id)

    if quantity > product.stock:
        _, total, count = get_cart_data()
        return False, f"Максимальна доступна кількість: {product.stock} шт.", 0.0, count, total

    if current_user.is_authenticated:
        item = CartItem.query.filter_by(user_id=current_user.id, product_id=product.id).first()
        if not item:
            item = CartItem(user_id=current_user.id, product_id=product.id, quantity=quantity)
            db.session.add(item)
        else:
            item.quantity = quantity
        db.session.commit()
    else:
        raw_cart = dict(session.get("cart", {}))
        raw_cart[str(product.id)] = quantity
        session["cart"] = raw_cart
        session.modified = True

    item_subtotal = round(product.price * quantity, 2)
    _, total, count = get_cart_data()
    return True, "Кількість оновлено.", item_subtotal, count, total


def remove_from_cart(product_id):
    if current_user.is_authenticated:
        item = CartItem.query.filter_by(user_id=current_user.id, product_id=product_id).first()
        if item:
            db.session.delete(item)
            db.session.commit()
    else:
        raw_cart = dict(session.get("cart", {}))
        raw_cart.pop(str(product_id), None)
        session["cart"] = raw_cart
        session.modified = True

    _, total, count = get_cart_data()
    return True, "Товар видалено з кошика.", 0.0, count, total


def clear_cart():
    if current_user.is_authenticated:
        CartItem.query.filter_by(user_id=current_user.id).delete()
        db.session.commit()
    else:
        session.pop("cart", None)


def merge_session_cart_to_user(user):
    raw_cart = session.pop("cart", None)
    if not raw_cart:
        return
    for pid_str, qty in raw_cart.items():
        if not str(pid_str).isdigit():
            continue
        product = db.session.get(Product, int(pid_str))
        if not product or not product.active or product.stock <= 0:
            continue
        item = CartItem.query.filter_by(user_id=user.id, product_id=product.id).first()
        if item:
            item.quantity = min(product.stock, item.quantity + int(qty))
        else:
            db.session.add(CartItem(
                user_id=user.id,
                product_id=product.id,
                quantity=min(product.stock, int(qty))
            ))
    db.session.commit()
