import unittest
from app import create_app, db, mail
from app.users.models import User
from app.products.models import Category, Product
from app.shop.models import Order, WishlistItem, Review


class ShopTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.client = self.app.test_client()
        with self.app.app_context():
            db.create_all()
            admin = User(username="shopadmin", email="admin@example.com", password="password123", role="admin")
            admin.hash_password()
            buyer = User(username="buyer", email="buyer@example.com", password="password123", role="customer")
            buyer.hash_password()
            other = User(username="other", email="other@example.com", password="password123", role="customer")
            other.hash_password()

            cat1 = Category(name="Laptops", description="Notebooks")
            cat2 = Category(name="Phones", description="Smartphones")
            db.session.add_all([admin, buyer, other, cat1, cat2])
            db.session.flush()

            products = [
                Product(name="Alpha Laptop", description="<p>Great laptop</p>", price=1000.0, stock=5, category_id=cat1.id, active=True),
                Product(name="Beta Phone", description="<p>Nice phone</p>", price=500.0, stock=10, category_id=cat2.id, active=True),
                Product(name="Zero Stock Item", description="<p>Sold out</p>", price=250.0, stock=0, category_id=cat2.id, active=True),
                Product(name="Gamma Tablet", description="<p>Tablet</p>", price=300.0, stock=3, category_id=cat2.id, active=True),
                Product(name="Delta Mouse", description="<p>Mouse</p>", price=50.0, stock=20, category_id=cat2.id, active=True),
                Product(name="Epsilon Keyboard", description="<p>Keyboard</p>", price=120.0, stock=15, category_id=cat1.id, active=True),
                Product(name="Zeta Monitor", description="<p>Monitor</p>", price=400.0, stock=7, category_id=cat1.id, active=True)
            ]
            db.session.add_all(products)
            db.session.commit()

            self.cat1_id = cat1.id
            self.cat2_id = cat2.id
            self.p_laptop_id = products[0].id
            self.p_phone_id = products[1].id
            self.p_zero_id = products[2].id

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def login(self, username, password="password123"):
        return self.client.post("/users/login", data={"username": username, "password": password}, follow_redirects=True)

    def test_search_filter_sort_and_pagination(self):
        res_search = self.client.get("/products/?q=Alpha")
        self.assertEqual(res_search.status_code, 200)
        self.assertIn(b"Alpha Laptop", res_search.data)
        self.assertNotIn(b"Beta Phone", res_search.data)

        res_filter = self.client.get(f"/products/?category_id={self.cat2_id}&in_stock=1&min_price=400")
        self.assertEqual(res_filter.status_code, 200)
        self.assertIn(b"Beta Phone", res_filter.data)
        self.assertNotIn(b"Zero Stock Item", res_filter.data)
        self.assertNotIn(b"Alpha Laptop", res_filter.data)

        res_page1 = self.client.get("/products/?sort=price_asc&page=1")
        self.assertIn(b"Delta Mouse", res_page1.data)
        res_page2 = self.client.get("/products/?sort=price_asc&page=2")
        self.assertEqual(res_page2.status_code, 200)
        self.assertIn(b"Alpha Laptop", res_page2.data)

    def test_cart_guest_merge_and_stock_limits(self):
        res_zero = self.client.post("/api/cart/add", json={"product_id": self.p_zero_id, "quantity": 1})
        self.assertEqual(res_zero.status_code, 400)

        res_add = self.client.post("/api/cart/add", json={"product_id": self.p_laptop_id, "quantity": 2})
        self.assertEqual(res_add.status_code, 200)
        self.assertEqual(res_add.get_json()["cart_count"], 2)

        res_over = self.client.post("/api/cart/add", json={"product_id": self.p_laptop_id, "quantity": 10})
        self.assertEqual(res_over.status_code, 400)

        self.login("buyer")
        cart_res = self.client.get("/cart")
        self.assertEqual(cart_res.status_code, 200)
        self.assertIn(b"Alpha Laptop", cart_res.data)
        self.assertIn(b"2000.00", cart_res.data)

        res_upd = self.client.patch(f"/api/cart/update/{self.p_laptop_id}", json={"quantity": 3})
        self.assertEqual(res_upd.status_code, 200)
        self.assertEqual(res_upd.get_json()["cart_total"], 3000.0)

        res_del = self.client.delete(f"/api/cart/remove/{self.p_laptop_id}")
        self.assertEqual(res_del.status_code, 200)
        self.assertEqual(res_del.get_json()["cart_count"], 0)

    def test_checkout_decrements_stock_and_sends_email(self):
        self.login("buyer")
        self.client.post("/api/cart/add", json={"product_id": self.p_laptop_id, "quantity": 2})

        with mail.record_messages() as outbox:
            res = self.client.post("/checkout", data={
                "full_name": "Ivan Petrenko",
                "email": "buyer@example.com",
                "phone": "+380991234567",
                "shipping_address": "Kyiv, Khreshchatyk 1",
                "notes": "Call before delivery"
            }, follow_redirects=True)
            self.assertEqual(res.status_code, 200)
            self.assertIn("Замовлення #1 успішно оформлено".encode("utf-8"), res.data)
            self.assertIn(b"2000.00", res.data)
            self.assertEqual(len(outbox), 1)
            self.assertIn("buyer@example.com", outbox[0].recipients)

        with self.app.app_context():
            laptop = db.session.get(Product, self.p_laptop_id)
            self.assertEqual(laptop.stock, 3)
            order = Order.query.first()
            self.assertIsNotNone(order)
            self.assertEqual(order.total_amount, 2000.0)
            order_id = order.id

        orders_res = self.client.get("/orders")
        self.assertIn(f"#{order_id}".encode("utf-8"), orders_res.data)

        self.client.get("/users/logout")
        self.login("other")
        forbidden_res = self.client.get(f"/orders/{order_id}")
        self.assertEqual(forbidden_res.status_code, 403)

    def test_admin_access_and_order_status_cancel_restores_stock(self):
        self.login("buyer")
        self.assertEqual(self.client.get("/admin/").status_code, 403)
        self.client.post("/api/cart/add", json={"product_id": self.p_phone_id, "quantity": 4})
        self.client.post("/checkout", data={
            "full_name": "Buyer One",
            "email": "buyer@example.com",
            "phone": "+380991112233",
            "shipping_address": "Lviv, Main St 5"
        })
        self.client.get("/users/logout")

        self.login("shopadmin")
        dash = self.client.get("/admin/")
        self.assertEqual(dash.status_code, 200)

        with self.app.app_context():
            order_id = Order.query.first().id
            self.assertEqual(db.session.get(Product, self.p_phone_id).stock, 6)

        with mail.record_messages() as outbox:
            res = self.client.post(f"/admin/orders/{order_id}", data={"status": "cancelled"}, follow_redirects=True)
            self.assertEqual(res.status_code, 200)
            self.assertEqual(len(outbox), 1)

        with self.app.app_context():
            self.assertEqual(db.session.get(Product, self.p_phone_id).stock, 10)
            self.assertEqual(db.session.get(Order, order_id).status, "cancelled")

    def test_admin_categories_management(self):
        self.login("shopadmin")
        res = self.client.post("/admin/categories", data={"name": "Audio", "description": "Headphones"}, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Audio", res.data)

        del_non_empty = self.client.post(f"/admin/categories/{self.cat1_id}/delete", follow_redirects=True)
        self.assertIn("Не можна видалити категорію".encode("utf-8"), del_non_empty.data)

    def test_wishlist_and_reviews(self):
        unauth_wish = self.client.post(f"/api/wishlist/toggle/{self.p_laptop_id}")
        self.assertEqual(unauth_wish.status_code, 401)

        self.login("buyer")
        w1 = self.client.post(f"/api/wishlist/toggle/{self.p_laptop_id}")
        self.assertEqual(w1.status_code, 200)
        self.assertTrue(w1.get_json()["in_wishlist"])

        w_page = self.client.get("/wishlist")
        self.assertEqual(w_page.status_code, 200)
        self.assertIn(b"Alpha Laptop", w_page.data)

        r_res = self.client.post(f"/products/{self.p_laptop_id}/review", data={
            "rating": 5,
            "comment": "Відмінний ноутбук, рекомендую!"
        }, follow_redirects=True)
        self.assertEqual(r_res.status_code, 200)
        self.assertIn("Відмінний ноутбук, рекомендую!".encode("utf-8"), r_res.data)

        with self.app.app_context():
            prod = db.session.get(Product, self.p_laptop_id)
            self.assertEqual(prod.avg_rating, 5.0)
            review_id = Review.query.first().id

        self.client.get("/users/logout")
        self.login("other")
        del_other = self.client.post(f"/products/{self.p_laptop_id}/review/{review_id}/delete")
        self.assertEqual(del_other.status_code, 403)

    def test_rest_api_products(self):
        res = self.client.get("/api/products?q=Beta")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["items"][0]["name"], "Beta Phone")

        detail = self.client.get(f"/api/products/{self.p_phone_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.get_json()["price"], 500.0)


if __name__ == "__main__":
    unittest.main()
