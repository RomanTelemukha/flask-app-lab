from flask_wtf import FlaskForm
from wtforms import StringField, SelectField, SubmitField
from wtforms.validators import DataRequired, Length, Optional


class CategoryForm(FlaskForm):
    name = StringField(
        "Назва категорії",
        validators=[
            DataRequired(message="Вкажіть назву категорії"),
            Length(min=2, max=128, message="Довжина від 2 до 128 символів")
        ]
    )
    description = StringField(
        "Короткий опис",
        validators=[Optional(), Length(max=255)]
    )
    submit = SubmitField("Зберегти категорію")


class OrderStatusForm(FlaskForm):
    status = SelectField(
        "Статус замовлення",
        choices=[
            ("pending", "Очікує підтвердження"),
            ("processing", "В обробці"),
            ("shipped", "Відправлено"),
            ("delivered", "Доставлено"),
            ("cancelled", "Скасовано")
        ],
        validators=[DataRequired()]
    )
    submit = SubmitField("Оновити статус")
