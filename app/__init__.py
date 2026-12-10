import os
from flask import Flask, render_template, request, abort, current_app
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_bcrypt import Bcrypt
from flask_login import LoginManager, current_user
from flask_mail import Mail
from flask_wtf.csrf import generate_csrf, validate_csrf, ValidationError
from sqlalchemy import MetaData
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase
from .config import config


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={
        "ix": 'ix_%(column_0_label)s',
        "uq": "uq_%(table_name)s_%(column_0_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s"
    })


db = SQLAlchemy(model_class=Base)
migrate = Migrate(render_as_batch=True)
bcrypt = Bcrypt()
mail = Mail()
login_manager = LoginManager()
login_manager.login_view = "users.login"
login_manager.login_message = "Please log in to access this page."
login_manager.login_message_category = "warning"


def create_app(config_name=None):
    if config_name is None:
        config_name = os.environ.get("FLASK_CONFIG", "default")

    app = Flask(__name__)
    os.makedirs(app.instance_path, exist_ok=True)
    app.config.from_object(config[config_name])
    app.config["SQLALCHEMY_ECHO"] = False
    config[config_name].init_app(app)

    db.init_app(app)
    migrate.init_app(app, db)
    bcrypt.init_app(app)
    mail.init_app(app)
    login_manager.init_app(app)
    app.jinja_env.globals["csrf_token"] = generate_csrf

    from .users import models as user_models
    from .products import models as product_models
    from .posts import post_bp, models as post_models
    from .shop import shop_bp, models as shop_models
    from .admin import admin_bp
    from .api import api_bp

    from .views import register_routes
    register_routes(app)

    from .users.views import users_bp
    from .products.views import products_bp
    from .shop import views as shop_views
    from .admin import views as admin_views
    from .api import views as api_views

    app.register_blueprint(users_bp, url_prefix="/users")
    app.register_blueprint(products_bp, url_prefix="/products")
    app.register_blueprint(products_bp, url_prefix="/product", name="product")
    app.register_blueprint(post_bp, url_prefix="/post")
    app.register_blueprint(post_bp, url_prefix="/posts", name="post")
    app.register_blueprint(shop_bp)
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(api_bp, url_prefix="/api")

    @app.before_request
    def check_csrf_for_mutations():
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            if current_app.config.get("TESTING") or not current_app.config.get("WTF_CSRF_ENABLED", True):
                return
            token = request.form.get("csrf_token") or request.headers.get("X-CSRFToken")
            try:
                validate_csrf(token)
            except ValidationError:
                abort(400)

    @app.context_processor
    def inject_shop_context():
        cart_count = 0
        wishlist_count = 0
        wishlist_ids = set()
        try:
            from .shop.services import get_cart_count
            from .shop.models import WishlistItem
            cart_count = get_cart_count()
            if current_user.is_authenticated:
                wishlist_rows = WishlistItem.query.filter_by(user_id=current_user.id).all()
                wishlist_ids = {row.product_id for row in wishlist_rows}
                wishlist_count = len(wishlist_ids)
        except OperationalError:
            pass
        return {
            "cart_count": cart_count,
            "wishlist_count": wishlist_count,
            "wishlist_ids": wishlist_ids
        }

    @app.errorhandler(403)
    def forbidden(e):
        return render_template("403.html", title="Доступ заборонено"), 403

    @app.errorhandler(404)
    def not_found(e):
        return render_template("404.html", title="Сторінку не знайдено"), 404

    return app


app = create_app()
