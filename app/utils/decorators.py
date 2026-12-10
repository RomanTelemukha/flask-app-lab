from functools import wraps
from flask import abort, redirect, url_for, flash, request, jsonify
from flask_login import current_user


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required"}), 401
            flash("Будь ласка, увійдіть у систему.", "warning")
            return redirect(url_for("users.login", next=request.url))
        if not current_user.is_admin:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Admin access required"}), 403
            abort(403)
        return f(*args, **kwargs)
    return decorated_function
