from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField, SubmitField
from wtforms.validators import DataRequired, Email, Length, Optional, Regexp


class CheckoutForm(FlaskForm):
    full_name = StringField(
        "ПІБ отримувача",
        validators=[
            DataRequired(message="Вкажіть ПІБ"),
            Length(min=2, max=120, message="Довжина від 2 до 120 символів")
        ]
    )
    email = StringField(
        "Електронна пошта",
        validators=[
            DataRequired(message="Вкажіть email"),
            Email(message="Некоректний формат email")
        ]
    )
    phone = StringField(
        "Номер телефону",
        validators=[
            DataRequired(message="Вкажіть номер телефону"),
            Regexp(r"^\+?[0-9\s\-()]{7,20}$", message="Некоректний формат номера телефону")
        ]
    )
    shipping_address = StringField(
        "Адреса доставки",
        validators=[
            DataRequired(message="Вкажіть адресу доставки"),
            Length(min=5, max=255, message="Вкажіть повну адресу доставки")
        ]
    )
    notes = TextAreaField(
        "Коментар до замовлення",
        validators=[Optional(), Length(max=500)],
        render_kw={"rows": 3, "placeholder": "Бажаний час доставки або відділення пошти..."}
    )
    submit = SubmitField("Підтвердити замовлення")
