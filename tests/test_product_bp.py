import io
import unittest
from PIL import Image
from app import create_app, db
from app.users.models import User
from app.products.models import Category, Product


def make_test_png():
    buf = io.BytesIO()
    img = Image.new("RGB", (20, 20), color="blue")
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


class ProductTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.client = self.app.test_client()
        with self.app.app_context():
            db.create_all()
            admin = User(username="admin", email="admin@test.com", password="secret", role="admin")
            admin.hash_password()
            c1 = Category(name="Ноутбуки", description="Ноутбуки")
            c2 = Category(name="Смартфони", description="Смартфони")
            c3 = Category(name="Аксесуари", description="Аксесуари")
            db.session.add_all([admin, c1, c2, c3])
            db.session.flush()
            self.cat_laptops_id = c1.id
            self.cat_acc_id = c3.id

            p1 = Product(name="Laptop", description="<p>Fast laptop</p>", price=1200.0, stock=10, category_id=c1.id, active=True)
            p2 = Product(name="Phone", description="<p>OLED phone</p>", price=800.0, stock=25, category_id=c2.id, active=True)
            p3 = Product(name="PC", description="<p>Gaming PC</p>", price=1800.0, stock=0, category_id=c1.id, active=True)
            db.session.add_all([p1, p2, p3])
            db.session.commit()
            self.p1_id = p1.id

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def login_admin(self):
        return self.client.post("/users/login", data={"username": "admin", "password": "secret"}, follow_redirects=True)

    def test_products_list(self):
        response = self.client.get("/products/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Laptop", response.data)
        self.assertIn(b"Phone", response.data)
        self.assertIn(b"PC", response.data)

        alt_response = self.client.get("/product")
        self.assertEqual(alt_response.status_code, 200)
        self.assertIn(b"Laptop", alt_response.data)

    def test_product_detail(self):
        response = self.client.get(f"/products/{self.p1_id}")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Laptop", response.data)
        self.assertIn(b"1200.00", response.data)

        alt_response = self.client.get(f"/product/{self.p1_id}")
        self.assertEqual(alt_response.status_code, 200)
        self.assertIn(b"Laptop", alt_response.data)

    def test_product_detail_not_found(self):
        response = self.client.get("/products/999")
        self.assertEqual(response.status_code, 404)

    def test_product_add_requires_admin(self):
        response = self.client.get("/products/add")
        self.assertEqual(response.status_code, 302)

    def test_product_add_get_admin(self):
        self.login_admin()
        response = self.client.get("/products/add")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"name", response.data)
        self.assertIn(b"price", response.data)

    def test_product_add_post_valid(self):
        self.login_admin()
        data = {
            "name": "Tablet",
            "description": "<p>Сучасний <strong>планшет</strong></p><script>alert(1)</script>",
            "price": "650.00",
            "category_id": str(self.cat_laptops_id),
            "stock": "15",
            "active": "y"
        }
        response = self.client.post("/products/add", data=data, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Tablet", response.data)
        with self.app.app_context():
            created = Product.query.filter_by(name="Tablet").first()
            self.assertIsNotNone(created)
            self.assertEqual(created.stock, 15)
            self.assertNotIn("<script>", created.description)
            self.assertIn("<strong>планшет</strong>", created.description)

    def test_product_add_post_with_image(self):
        self.login_admin()
        data = {
            "name": "Mouse",
            "description": "<p>Бездротова ергономічна мишка.</p>",
            "price": "45.00",
            "category_id": str(self.cat_acc_id),
            "stock": "50",
            "active": "y",
            "image": (make_test_png(), "mouse.png")
        }
        response = self.client.post("/products/add", data=data, content_type="multipart/form-data", follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Mouse", response.data)
        with self.app.app_context():
            created = Product.query.filter_by(name="Mouse").first()
            self.assertIsNotNone(created)
            self.assertTrue(created.image.startswith("uploads/"))

    def test_product_add_post_invalid(self):
        self.login_admin()
        data = {
            "name": "X",
            "description": "Опис",
            "price": "-10",
            "category_id": str(self.cat_laptops_id),
            "stock": "-5"
        }
        response = self.client.post("/products/add", data=data)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Назва повинна містити від 3 до 100 символів".encode("utf-8"), response.data)

    def test_product_edit_get(self):
        self.login_admin()
        response = self.client.get(f"/products/{self.p1_id}/edit")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Laptop", response.data)

    def test_product_edit_post(self):
        self.login_admin()
        data = {
            "name": "Laptop Gaming",
            "description": "<p>Оновлений потужний ноутбук.</p>",
            "price": "1400.00",
            "category_id": str(self.cat_laptops_id),
            "stock": "8",
            "active": "y"
        }
        response = self.client.post(f"/products/{self.p1_id}/edit", data=data, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Laptop Gaming", response.data)
        self.assertIn(b"1400.00", response.data)

    def test_product_delete(self):
        self.login_admin()
        response = self.client.post(f"/products/{self.p1_id}/delete", follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        check_response = self.client.get(f"/products/{self.p1_id}")
        self.assertEqual(check_response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
