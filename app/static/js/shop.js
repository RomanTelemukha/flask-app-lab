function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
}

function showShopToast(message, isSuccess = true) {
    const container = document.getElementById("shop-toast-container");
    if (!container) return;

    const toastEl = document.createElement("div");
    toastEl.className = `toast align-items-center text-white border-0 ${isSuccess ? "bg-success" : "bg-danger"}`;
    toastEl.setAttribute("role", "alert");
    toastEl.innerHTML = `
        <div class="d-flex">
            <div class="toast-body">${message}</div>
            <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button>
        </div>
    `;
    container.appendChild(toastEl);
    const toast = new bootstrap.Toast(toastEl, { delay: 3000 });
    toast.show();
    toastEl.addEventListener("hidden.bs.toast", () => toastEl.remove());
}

function updateNavbarCartBadge(count) {
    const badge = document.getElementById("cart-badge");
    if (badge) {
        badge.textContent = count;
        badge.classList.toggle("d-none", Number(count) <= 0);
    }
}

function updateNavbarWishlistBadge(count) {
    const badge = document.getElementById("wishlist-badge");
    if (badge) {
        badge.textContent = count;
        badge.classList.toggle("d-none", Number(count) <= 0);
    }
}

document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".js-add-to-cart").forEach((btn) => {
        btn.addEventListener("click", async (e) => {
            e.preventDefault();
            const productId = btn.dataset.productId;
            const qtyInput = document.getElementById(btn.dataset.qtyTarget || "");
            const quantity = qtyInput ? Math.max(1, parseInt(qtyInput.value || "1", 10)) : 1;

            try {
                const res = await fetch("/api/cart/add", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        "X-CSRFToken": getCsrfToken()
                    },
                    body: JSON.stringify({ product_id: Number(productId), quantity })
                });
                const data = await res.json();
                if (res.ok && data.ok) {
                    updateNavbarCartBadge(data.cart_count);
                    showShopToast(data.message, true);
                } else {
                    showShopToast(data.message || "Помилка додавання в кошик", false);
                }
            } catch {
                showShopToast("Помилка з'єднання із сервером", false);
            }
        });
    });

    document.querySelectorAll(".js-wishlist-toggle").forEach((btn) => {
        btn.addEventListener("click", async (e) => {
            e.preventDefault();
            const productId = btn.dataset.productId;
            try {
                const res = await fetch(`/api/wishlist/toggle/${productId}`, {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        "X-CSRFToken": getCsrfToken()
                    }
                });
                if (res.status === 401) {
                    window.location.href = "/users/login";
                    return;
                }
                const data = await res.json();
                if (res.ok && data.ok) {
                    const icon = btn.querySelector("i");
                    if (icon) {
                        icon.className = data.in_wishlist ? "bi bi-heart-fill text-danger" : "bi bi-heart text-secondary";
                    }
                    const label = btn.querySelector(".js-wishlist-label");
                    if (label) {
                        label.textContent = data.in_wishlist ? "В обраному" : "В обране";
                    }
                    updateNavbarWishlistBadge(data.wishlist_count);
                    showShopToast(data.message, true);
                    if (btn.dataset.removeRowOnUnwish === "1" && !data.in_wishlist) {
                        const card = btn.closest(".js-wishlist-card");
                        if (card) card.remove();
                    }
                } else {
                    showShopToast(data.message || "Помилка оновлення обраного", false);
                }
            } catch {
                showShopToast("Помилка з'єднання із сервером", false);
            }
        });
    });

    async function sendCartUpdate(productId, quantity, rowEl) {
        try {
            const res = await fetch(`/api/cart/update/${productId}`, {
                method: "PATCH",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": getCsrfToken()
                },
                body: JSON.stringify({ quantity })
            });
            const data = await res.json();
            if (res.ok && data.ok) {
                updateNavbarCartBadge(data.cart_count);
                const totalEl = document.getElementById("cart-total");
                if (totalEl) totalEl.textContent = `$${Number(data.cart_total).toFixed(2)}`;
                const countEl = document.getElementById("cart-items-count");
                if (countEl) countEl.textContent = data.cart_count;
                if (quantity <= 0) {
                    rowEl.remove();
                    if (data.cart_count === 0) window.location.reload();
                } else {
                    const subtotalEl = rowEl.querySelector(".js-item-subtotal");
                    if (subtotalEl) subtotalEl.textContent = `$${Number(data.item_subtotal).toFixed(2)}`;
                }
            } else {
                showShopToast(data.message || "Не вдалося оновити кошик", false);
            }
        } catch {
            showShopToast("Помилка з'єднання із сервером", false);
        }
    }

    document.querySelectorAll(".js-cart-row").forEach((row) => {
        const productId = row.dataset.productId;
        const input = row.querySelector(".js-cart-qty-input");
        const minusBtn = row.querySelector(".js-cart-minus");
        const plusBtn = row.querySelector(".js-cart-plus");
        const removeBtn = row.querySelector(".js-cart-remove");

        if (minusBtn && input) {
            minusBtn.addEventListener("click", () => {
                const nextQty = Math.max(1, parseInt(input.value || "1", 10) - 1);
                input.value = nextQty;
                sendCartUpdate(productId, nextQty, row);
            });
        }
        if (plusBtn && input) {
            plusBtn.addEventListener("click", () => {
                const maxStock = parseInt(input.getAttribute("max") || "999", 10);
                const nextQty = Math.min(maxStock, parseInt(input.value || "1", 10) + 1);
                input.value = nextQty;
                sendCartUpdate(productId, nextQty, row);
            });
        }
        if (input) {
            input.addEventListener("change", () => {
                const val = Math.max(1, parseInt(input.value || "1", 10));
                input.value = val;
                sendCartUpdate(productId, val, row);
            });
        }
        if (removeBtn) {
            removeBtn.addEventListener("click", async (e) => {
                e.preventDefault();
                try {
                    const res = await fetch(`/api/cart/remove/${productId}`, {
                        method: "DELETE",
                        headers: { "X-CSRFToken": getCsrfToken() }
                    });
                    const data = await res.json();
                    if (res.ok && data.ok) {
                        row.remove();
                        updateNavbarCartBadge(data.cart_count);
                        const totalEl = document.getElementById("cart-total");
                        if (totalEl) totalEl.textContent = `$${Number(data.cart_total).toFixed(2)}`;
                        const countEl = document.getElementById("cart-items-count");
                        if (countEl) countEl.textContent = data.cart_count;
                        showShopToast(data.message, true);
                        if (data.cart_count === 0) window.location.reload();
                    }
                } catch {
                    showShopToast("Помилка видалення товару", false);
                }
            });
        }
    });
});
