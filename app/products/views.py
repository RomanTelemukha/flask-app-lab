from flask import Blueprint, render_template, abort, redirect, url_for, flash, request
from flask_login import login_required, current_user
from sqlalchemy import or_, func
from app import db
from app.shop.models import Review, WishlistItem, OrderItem
from app.utils.decorators import admin_required
from app.utils.helpers import save_product_image, sanitize_html
from .models import Product, Category
from .forms import ProductForm, ReviewForm

products_bp = Blueprint("products", __name__, template_folder="templates")


@products_bp.route("")
@products_bp.route("/")
def product_list():
    q = request.args.get("q", "").strip()
    category_id = request.args.get("category_id", type=int)
    min_price = request.args.get("min_price", type=float)
    max_price = request.args.get("max_price", type=float)
    in_stock = request.args.get("in_stock") == "1"
    sort = request.args.get("sort", "newest")
    page = request.args.get("page", 1, type=int)

    stmt = db.select(Product).where(Product.active == True)

    if q:
        stmt = stmt.where(
            or_(
                Product.name.ilike(f"%{q}%"),
                Product.description.ilike(f"%{q}%")
            )
        )
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)
    if min_price is not None:
        stmt = stmt.where(Product.price >= min_price)
    if max_price is not None:
        stmt = stmt.where(Product.price <= max_price)
    if in_stock:
        stmt = stmt.where(Product.stock > 0)

    if sort == "price_asc":
        stmt = stmt.order_by(Product.price.asc())
    elif sort == "price_desc":
        stmt = stmt.order_by(Product.price.desc())
    elif sort == "name_asc":
        stmt = stmt.order_by(Product.name.asc())
    elif sort == "rating_desc":
        stmt = (
            stmt.outerjoin(Review)
            .group_by(Product.id)
            .order_by(func.coalesce(func.avg(Review.rating), 0).desc(), Product.id.desc())
        )
    else:
        stmt = stmt.order_by(Product.created_at.desc(), Product.id.desc())

    pagination = db.paginate(stmt, page=page, per_page=6, error_out=False)
    categories = Category.query.order_by(Category.name.asc()).all()

    return render_template(
        "products/products.html",
        products=pagination.items,
        pagination=pagination,
        categories=categories,
        q=q,
        category_id=category_id,
        min_price=min_price,
        max_price=max_price,
        in_stock=in_stock,
        sort=sort,
        title="Каталог товарів"
    )


@products_bp.route("/add", methods=["GET", "POST"])
@admin_required
def product_add():
    form = ProductForm()
    categories = Category.query.order_by(Category.name.asc()).all()
    form.category_id.choices = [(c.id, c.name) for c in categories]

    if not categories:
        flash("Спочатку створіть хоча б одну категорію.", "warning")
        return redirect(url_for("admin.categories"))

    if form.validate_on_submit():
        image_path = None
        if form.image.data and getattr(form.image.data, "filename", None):
            try:
                image_path = save_product_image(form.image.data)
            except ValueError as err:
                form.image.errors.append(str(err))
                return render_template("products/add_product.html", form=form, title="Додати товар")

        product = Product(
            name=form.name.data.strip(),
            category_id=form.category_id.data,
            price=float(form.price.data),
            stock=int(form.stock.data),
            description=sanitize_html(form.description.data),
            active=form.active.data,
            image=image_path
        )
        db.session.add(product)
        db.session.commit()
        flash("Товар успішно додано!", "success")
        return redirect(url_for("products.product_list"))
    return render_template("products/add_product.html", form=form, title="Додати товар")


@products_bp.route("/<int:product_id>")
def product_detail(product_id):
    product = db.session.get(Product, product_id)
    if product is None or (not product.active and not (current_user.is_authenticated and current_user.is_admin)):
        abort(404)

    review_form = ReviewForm()
    user_review = None
    in_wishlist = False

    if current_user.is_authenticated:
        user_review = Review.query.filter_by(user_id=current_user.id, product_id=product.id).first()
        if user_review and request.method == "GET":
            review_form.rating.data = user_review.rating
            review_form.comment.data = user_review.comment
        in_wishlist = WishlistItem.query.filter_by(user_id=current_user.id, product_id=product.id).first() is not None

    related_products = []
    if product.category_id:
        related_products = Product.query.filter(
            Product.category_id == product.category_id,
            Product.id != product.id,
            Product.active == True
        ).limit(3).all()

    return render_template(
        "products/detail_product.html",
        product=product,
        review_form=review_form,
        user_review=user_review,
        in_wishlist=in_wishlist,
        related_products=related_products,
        title=product.name
    )


@products_bp.route("/<int:product_id>/review", methods=["POST"])
@login_required
def add_review(product_id):
    product = db.session.get(Product, product_id)
    if product is None or not product.active:
        abort(404)

    form = ReviewForm()
    if form.validate_on_submit():
        existing = Review.query.filter_by(user_id=current_user.id, product_id=product.id).first()
        if existing:
            existing.rating = form.rating.data
            existing.comment = form.comment.data.strip()
            flash("Ваш відгук оновлено!", "success")
        else:
            review = Review(
                user_id=current_user.id,
                product_id=product.id,
                rating=form.rating.data,
                comment=form.comment.data.strip()
            )
            db.session.add(review)
            flash("Дякуємо за відгук!", "success")
        db.session.commit()
    else:
        for field_errors in form.errors.values():
            for err in field_errors:
                flash(err, "danger")
    return redirect(url_for("products.product_detail", product_id=product.id))


@products_bp.route("/<int:product_id>/review/<int:review_id>/delete", methods=["POST"])
@login_required
def delete_review(product_id, review_id):
    review = db.session.get(Review, review_id)
    if review is None or review.product_id != product_id:
        abort(404)
    if review.user_id != current_user.id and not current_user.is_admin:
        abort(403)
    db.session.delete(review)
    db.session.commit()
    flash("Відгук видалено.", "info")
    return redirect(url_for("products.product_detail", product_id=product_id))


@products_bp.route("/<int:product_id>/edit", methods=["GET", "POST"])
@admin_required
def product_edit(product_id):
    product = db.session.get(Product, product_id)
    if product is None:
        abort(404)

    form = ProductForm(obj=product)
    categories = Category.query.order_by(Category.name.asc()).all()
    form.category_id.choices = [(c.id, c.name) for c in categories]

    if form.validate_on_submit():
        if form.image.data and getattr(form.image.data, "filename", None):
            try:
                product.image = save_product_image(form.image.data)
            except ValueError as err:
                form.image.errors.append(str(err))
                return render_template("products/edit_product.html", form=form, product=product, title="Редагувати товар")

        product.name = form.name.data.strip()
        product.category_id = form.category_id.data
        product.price = float(form.price.data)
        product.stock = int(form.stock.data)
        product.description = sanitize_html(form.description.data)
        product.active = form.active.data
        db.session.commit()
        flash("Товар успішно оновлено!", "success")
        return redirect(url_for("products.product_detail", product_id=product.id))
    return render_template("products/edit_product.html", form=form, product=product, title="Редагувати товар")


@products_bp.route("/<int:product_id>/delete", methods=["POST"])
@admin_required
def product_delete(product_id):
    product = db.session.get(Product, product_id)
    if product is None:
        abort(404)
    OrderItem.query.filter_by(product_id=product.id).update({"product_id": None})
    db.session.delete(product)
    db.session.commit()
    flash("Товар успішно видалено!", "info")
    return redirect(url_for("products.product_list"))
