from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed
from wtforms import StringField, TextAreaField, DecimalField, IntegerField, SelectField, BooleanField, SubmitField
from wtforms.validators import DataRequired, InputRequired, Length, NumberRange


class ProductForm(FlaskForm):
    name = StringField(
        "Назва товару",
        validators=[
            DataRequired(message="Це поле є обов'язковим"),
            Length(min=3, max=100, message="Назва повинна містити від 3 до 100 символів")
        ]
    )
    category_id = SelectField(
        "Категорія",
        coerce=int,
        validators=[DataRequired(message="Оберіть категорію")]
    )
    price = DecimalField(
        "Ціна ($)",
        places=2,
        validators=[
            InputRequired(message="Вкажіть ціну"),
            NumberRange(min=0.01, message="Ціна повинна бути додатною")
        ]
    )
    stock = IntegerField(
        "Залишок на складі (шт.)",
        validators=[
            InputRequired(message="Вкажіть кількість"),
            NumberRange(min=0, message="Кількість не може бути від'ємною")
        ],
        default=0
    )
    description = TextAreaField(
        "Опис товару",
        validators=[DataRequired(message="Це поле є обов'язковим")],
        render_kw={"rows": 6}
    )
    active = BooleanField("Активний товар (показувати в каталозі)", default=True)
    image = FileField(
        "Зображення товару",
        validators=[
            FileAllowed(["jpg", "jpeg", "png", "webp"], "Дозволені лише формати JPG, JPEG, PNG та WEBP")
        ]
    )
    submit = SubmitField("Зберегти")


class ReviewForm(FlaskForm):
    rating = SelectField(
        "Оцінка",
        coerce=int,
        choices=[
            (5, "5 — Відмінно"),
            (4, "4 — Добре"),
            (3, "3 — Задовільно"),
            (2, "2 — Погано"),
            (1, "1 — Жахливо")
        ],
        validators=[DataRequired(message="Оберіть оцінку")]
    )
    comment = TextAreaField(
        "Ваш відгук",
        validators=[
            DataRequired(message="Напишіть текст відгуку"),
            Length(min=3, max=1000, message="Відгук має містити від 3 до 1000 символів")
        ],
        render_kw={"rows": 3, "placeholder": "Поділіться враженнями про товар..."}
    )
    submit = SubmitField("Опублікувати відгук")
