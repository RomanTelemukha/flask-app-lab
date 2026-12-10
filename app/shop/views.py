from flask import render_template, redirect, url_for, flash, request, abort
from flask_login import login_required, current_user
from app import db
from app.products.models import Product
from app.utils.email import send_order_confirmation_email, ORDER_STATUS_LABELS
from . import shop_bp
from .models import Order, OrderItem, WishlistItem
from .forms import CheckoutForm
from .services import get_cart_data, add_to_cart, update_cart_item, remove_from_cart, clear_cart


@shop_bp.route("/cart")
def cart():
    items, total, count = get_cart_data()
    return render_template("shop/cart.html", items=items, total=total, count=count, title="Кошик")


@shop_bp.route("/cart/add/<int:product_id>", methods=["POST"])
def cart_add(product_id):
    qty = request.form.get("quantity", 1, type=int)
    ok, msg, _, _, _ = add_to_cart(product_id, qty)
    flash(msg, "success" if ok else "danger")
    return redirect(request.referrer or url_for("products.product_list"))


@shop_bp.route("/cart/update/<int:product_id>", methods=["POST"])
def cart_update(product_id):
    qty = request.form.get("quantity", 1, type=int)
    ok, msg, _, _, _ = update_cart_item(product_id, qty)
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("shop.cart"))


@shop_bp.route("/cart/remove/<int:product_id>", methods=["POST"])
def cart_remove(product_id):
    _, msg, _, _, _ = remove_from_cart(product_id)
    flash(msg, "info")
    return redirect(url_for("shop.cart"))


@shop_bp.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    items, total, count = get_cart_data()
    if not items:
        flash("Ваш кошик порожній. Додайте товари перед оформленням замовлення.", "warning")
        return redirect(url_for("products.product_list"))

    form = CheckoutForm()
    if request.method == "GET":
        form.full_name.data = current_user.username
        form.email.data = current_user.email

    if form.validate_on_submit():
        for entry in items:
            product = db.session.get(Product, entry["product"].id)
            if not product or not product.active:
                flash(f"Товар «{entry['product'].name}» більше недоступний.", "danger")
                return redirect(url_for("shop.cart"))
            if entry["quantity"] > product.stock:
                flash(f"Недостатньо товару «{product.name}» на складі (доступно {product.stock} шт.).", "danger")
                return redirect(url_for("shop.cart"))

        order = Order(
            user_id=current_user.id,
            full_name=form.full_name.data.strip(),
            email=form.email.data.strip(),
            phone=form.phone.data.strip(),
            shipping_address=form.shipping_address.data.strip(),
            notes=(form.notes.data or "").strip(),
            total_amount=total,
            status="pending"
        )
        db.session.add(order)
        db.session.flush()

        for entry in items:
            product = db.session.get(Product, entry["product"].id)
            product.stock -= entry["quantity"]
            order_item = OrderItem(
                order_id=order.id,
                product_id=product.id,
                product_name=product.name,
                unit_price=product.price,
                quantity=entry["quantity"]
            )
            db.session.add(order_item)

        db.session.commit()
        clear_cart()
        send_order_confirmation_email(order)
        flash(f"Замовлення #{order.id} успішно оформлено! Підтвердження надіслано на {order.email}.", "success")
        return redirect(url_for("shop.order_detail", order_id=order.id))

    return render_template("shop/checkout.html", form=form, items=items, total=total, count=count, title="Оформлення замовлення")


@shop_bp.route("/orders")
@login_required
def order_list():
    orders = Order.query.filter_by(user_id=current_user.id).order_by(Order.created_at.desc(), Order.id.desc()).all()
    return render_template("shop/orders.html", orders=orders, status_labels=ORDER_STATUS_LABELS, title="Мої замовлення")


@shop_bp.route("/orders/<int:order_id>")
@login_required
def order_detail(order_id):
    order = db.session.get(Order, order_id)
    if order is None:
        abort(404)
    if order.user_id != current_user.id and not current_user.is_admin:
        abort(403)
    return render_template("shop/order_detail.html", order=order, status_labels=ORDER_STATUS_LABELS, title=f"Замовлення #{order.id}")


@shop_bp.route("/wishlist")
@login_required
def wishlist():
    items = WishlistItem.query.filter_by(user_id=current_user.id).order_by(WishlistItem.created_at.desc()).all()
    products = [item.product for item in items if item.product and item.product.active]
    return render_template("shop/wishlist.html", products=products, title="Список обраного")


@shop_bp.route("/wishlist/toggle/<int:product_id>", methods=["POST"])
@login_required
def wishlist_toggle(product_id):
    product = db.session.get(Product, product_id)
    if product is None or not product.active:
        abort(404)
    existing = WishlistItem.query.filter_by(user_id=current_user.id, product_id=product.id).first()
    if existing:
        db.session.delete(existing)
        db.session.commit()
        flash(f"«{product.name}» видалено зі списку обраного.", "info")
    else:
        db.session.add(WishlistItem(user_id=current_user.id, product_id=product.id))
        db.session.commit()
        flash(f"«{product.name}» додано до обраного!", "success")
    return redirect(request.referrer or url_for("products.product_detail", product_id=product.id))
