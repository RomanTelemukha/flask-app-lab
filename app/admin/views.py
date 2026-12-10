from flask import render_template, redirect, url_for, flash, request, abort
from sqlalchemy import func
from app import db
from app.products.models import Product, Category
from app.shop.models import Order
from app.users.models import User
from app.utils.decorators import admin_required
from app.utils.email import send_order_status_email, ORDER_STATUS_LABELS
from . import admin_bp
from .forms import CategoryForm, OrderStatusForm


@admin_bp.route("/")
@admin_required
def dashboard():
    total_products = Product.query.count()
    active_products = Product.query.filter_by(active=True).count()
    low_stock_products = Product.query.filter(Product.stock <= 5).order_by(Product.stock.asc()).all()
    total_categories = Category.query.count()
    total_orders = Order.query.count()
    pending_orders = Order.query.filter_by(status="pending").count()
    total_users = User.query.count()
    revenue = db.session.scalar(
        db.select(func.coalesce(func.sum(Order.total_amount), 0.0)).where(Order.status != "cancelled")
    ) or 0.0
    recent_orders = Order.query.order_by(Order.created_at.desc(), Order.id.desc()).limit(6).all()

    return render_template(
        "admin/dashboard.html",
        total_products=total_products,
        active_products=active_products,
        low_stock_products=low_stock_products,
        total_categories=total_categories,
        total_orders=total_orders,
        pending_orders=pending_orders,
        total_users=total_users,
        revenue=round(float(revenue), 2),
        recent_orders=recent_orders,
        status_labels=ORDER_STATUS_LABELS,
        title="Адмін-панель"
    )


@admin_bp.route("/products")
@admin_required
def products():
    q = request.args.get("q", "").strip()
    stmt = db.select(Product).order_by(Product.id.desc())
    if q:
        stmt = stmt.where(Product.name.ilike(f"%{q}%"))
    all_products = db.session.scalars(stmt).all()
    return render_template("admin/products.html", products=all_products, q=q, title="Керування товарами")


@admin_bp.route("/categories", methods=["GET", "POST"])
@admin_required
def categories():
    form = CategoryForm()
    if form.validate_on_submit():
        name = form.name.data.strip()
        existing = Category.query.filter(func.lower(Category.name) == name.lower()).first()
        if existing:
            flash("Категорія з такою назвою вже існує.", "danger")
        else:
            category = Category(name=name, description=(form.description.data or "").strip() or None)
            db.session.add(category)
            db.session.commit()
            flash(f"Категорію «{category.name}» створено!", "success")
            return redirect(url_for("admin.categories"))
    all_categories = Category.query.order_by(Category.name.asc()).all()
    return render_template("admin/categories.html", categories=all_categories, form=form, title="Категорії товарів")


@admin_bp.route("/categories/<int:category_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_category(category_id):
    category = db.session.get(Category, category_id)
    if category is None:
        abort(404)
    form = CategoryForm(obj=category)
    if form.validate_on_submit():
        name = form.name.data.strip()
        existing = Category.query.filter(func.lower(Category.name) == name.lower(), Category.id != category.id).first()
        if existing:
            flash("Інша категорія з такою назвою вже існує.", "danger")
        else:
            category.name = name
            category.description = (form.description.data or "").strip() or None
            db.session.commit()
            flash("Категорію оновлено!", "success")
            return redirect(url_for("admin.categories"))
    return render_template("admin/edit_category.html", form=form, category=category, title="Редагувати категорію")


@admin_bp.route("/categories/<int:category_id>/delete", methods=["POST"])
@admin_required
def delete_category(category_id):
    category = db.session.get(Category, category_id)
    if category is None:
        abort(404)
    if category.products:
        flash("Не можна видалити категорію, до якої прив'язані товари.", "danger")
        return redirect(url_for("admin.categories"))
    db.session.delete(category)
    db.session.commit()
    flash("Категорію видалено.", "info")
    return redirect(url_for("admin.categories"))


@admin_bp.route("/orders")
@admin_required
def orders():
    status = request.args.get("status", "").strip()
    stmt = db.select(Order).order_by(Order.created_at.desc(), Order.id.desc())
    if status:
        stmt = stmt.where(Order.status == status)
    all_orders = db.session.scalars(stmt).all()
    return render_template(
        "admin/orders.html",
        orders=all_orders,
        current_status=status,
        status_labels=ORDER_STATUS_LABELS,
        title="Керування замовленнями"
    )


@admin_bp.route("/orders/<int:order_id>", methods=["GET", "POST"])
@admin_required
def order_detail(order_id):
    order = db.session.get(Order, order_id)
    if order is None:
        abort(404)
    form = OrderStatusForm(status=order.status)
    if form.validate_on_submit():
        old_status = order.status
        new_status = form.status.data
        if old_status != new_status:
            if new_status == "cancelled" and old_status != "cancelled":
                for item in order.items:
                    if item.product:
                        item.product.stock += item.quantity
            elif old_status == "cancelled" and new_status != "cancelled":
                for item in order.items:
                    if item.product and item.product.stock < item.quantity:
                        flash(f"Недостатньо залишку товару «{item.product_name}» для відновлення замовлення.", "danger")
                        return redirect(url_for("admin.order_detail", order_id=order.id))
                for item in order.items:
                    if item.product:
                        item.product.stock -= item.quantity

            order.status = new_status
            db.session.commit()
            send_order_status_email(order, old_status)
            flash(f"Статус замовлення #{order.id} оновлено. Сповіщення надіслано.", "success")
        return redirect(url_for("admin.order_detail", order_id=order.id))

    return render_template(
        "admin/order_detail.html",
        order=order,
        form=form,
        status_labels=ORDER_STATUS_LABELS,
        title=f"Адмін — Замовлення #{order.id}"
    )
