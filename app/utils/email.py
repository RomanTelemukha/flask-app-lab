import os
import logging
from flask import current_app, render_template
from flask_mail import Message
from app import mail

log_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "mail.log")
mail_logger = logging.getLogger("shop_mail")
mail_logger.setLevel(logging.INFO)
if not mail_logger.handlers:
    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
    mail_logger.addHandler(handler)

ORDER_STATUS_LABELS = {
    "pending": "Очікує підтвердження",
    "processing": "В обробці",
    "shipped": "Відправлено",
    "delivered": "Доставлено",
    "cancelled": "Скасовано"
}


def send_email(subject, recipients, html_body, text_body=""):
    msg = Message(
        subject=subject,
        recipients=recipients,
        sender=current_app.config.get("MAIL_DEFAULT_SENDER", "noreply@techshop.local"),
        body=text_body,
        html=html_body
    )
    mail_logger.info(f"Email to={recipients} subject='{subject}'")
    try:
        mail.send(msg)
        return True
    except Exception as exc:
        mail_logger.warning(f"Mail send fallback logged: {exc}")
        return False


def send_order_confirmation_email(order):
    subject = f"Замовлення #{order.id} успішно оформлено — TechShop"
    html_body = render_template("emails/order_confirmation.html", order=order, status_labels=ORDER_STATUS_LABELS)
    text_body = f"Дякуємо за замовлення #{order.id}! Загальна сума: ${order.total_amount:.2f}. Статус: {ORDER_STATUS_LABELS.get(order.status, order.status)}."
    return send_email(subject, [order.email], html_body, text_body)


def send_order_status_email(order, old_status):
    new_label = ORDER_STATUS_LABELS.get(order.status, order.status)
    old_label = ORDER_STATUS_LABELS.get(old_status, old_status)
    subject = f"Статус замовлення #{order.id} змінено: {new_label}"
    html_body = render_template(
        "emails/order_status.html",
        order=order,
        old_label=old_label,
        new_label=new_label
    )
    text_body = f"Статус вашого замовлення #{order.id} змінено з '{old_label}' на '{new_label}'."
    return send_email(subject, [order.email], html_body, text_body)
