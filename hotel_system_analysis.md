# Hotel Booking & Reservation System – Pre‑Billing Review

## 1️⃣ Project Overview
- **Core apps**: `Admin`, `Staff`, `Billing` (currently scaffold only).
- **Static assets**: `Static/style/portal.css` defines `--portal-plum` (dark purple) and base font size (`16px`).
- **Templates**: admin and staff share a common layout extending `layout.html`.
- **Routing**: `Staff/urls.py` correctly maps `reservations/`, `rooms/`, `contacts/` to view functions added in `Staff/views.py`.
- **Navigation**: Links have been updated to use `{% url %}` tags; the sidebar now uses the dark‑purple primary color without gradients.

## 2️⃣ Security & Configuration
- **Secret Management**: `.env` is present but not loaded anywhere. Add `python‑dotenv` and `django‑environ` to read secrets (e.g., `SECRET_KEY`, DB credentials) at runtime.
- **CSRF & XSS**: All forms already include `{% csrf_token %}`. Ensure any AJAX endpoints (`contacts.js`, `rooms.js`) also enforce CSRF via the `X-CSRFToken` header.
- **Sensitive Files**: `.env` and `db.sqlite3` should be excluded from version control (`.gitignore` already does this) and **never** served by the web server.
- **Authentication**: Staff login view (`staff_login`) should use Django’s built‑in `LoginView` or a custom view that **locks out** after several failed attempts.

## 3️⃣ Performance & Best‑Practice Optimisations
- **Static File Caching**: Enable `WhiteNoise` (or configure the production web server) to add `Cache‑Control` headers for CSS/JS assets.
- **Database Queries**:
  - `rooms.html` iterates over `rooms` and performs joins per row. Use `select_related`/`prefetch_related` in the view to minimise queries.
  - Add pagination at the DB level (`.only('field')`) for large datasets.
- **Template Inheritance**: All staff pages correctly extend `layout.html`. Consider moving repetitive blocks (e.g., the sidebar) into a separate include (`_sidebar.html`).
- **CSS**: Font size is set globally (`body { font-size: 16px; }`). Verify no other selectors override it.

## 4️⃣ Code Quality & Maintainability
- **Views Separation**:
  - Current `Staff/views.py` mixes all view functions. Split them into modules (`dashboard.py`, `reservations.py`, `rooms.py`, `contacts.py`) and import in `__init__.py` for clarity.
- **URL Namespacing**: Already namespaced with `app_name = 'staff'`. Do the same for `admin` and `billing` when they are fleshed out.
- **DRY URLs**: Use `path('', views.staff_dashboard, name='dashboard')` for the base staff path instead of a separate `/overview/` endpoint.
- **Error Handling**: Wrap DB calls in `try/except` blocks and return a friendly error page (`500.html`).
- **Logging**: Add a `logging` configuration in `settings.py` to capture warnings and errors (especially for billing).

## 5️⃣ Billing App – Next Steps
| Area | Recommended Action | Why |
|------|-------------------|-----|
| **Models** | Define `Invoice`, `Payment`, `Transaction` models with proper fields (amount, currency, status, timestamps). | Provides a persistent record for all financial activity.
| **Views** | Create class‑based `InvoiceListView`, `InvoiceDetailView`, `CreatePaymentView`. Use `login_required` and permission checks (`staff` vs `admin`). | Clear separation of read/write operations and security.
| **URLs** | Add `billing/urls.py` with namespace `billing` and include it in the project root `urls.py`. | Keeps routing organised.
| **Templates** | Add `billing/templates/billing/` with `invoice_list.html`, `invoice_detail.html`, `payment_form.html`. Reuse the existing `layout.html`. | Consistent UI across apps.
| **Payment Integration** | Choose a provider (Stripe, PayPal). Install the SDK, store API keys in `.env`, and create a service layer (`billing/services.py`) to handle token creation, webhook verification, idempotent charge retries. | Reduces coupling and eases future provider swaps.
| **Testing** | Write unit tests for models, view logic, and integration tests for webhook handling. Use Django’s `TestCase` and `requests-mock` for external calls. | Guarantees reliability before production rollout.
| **Security** | Validate incoming webhook signatures, enforce HTTPS, and never store raw credit‑card numbers. Use Django’s `DecimalField` for monetary values and `django-money` if multi‑currency is needed. | PCI‑DSS compliance.

## 6️⃣ Quick Checklist Before Billing Launch
- [ ] Secret keys loaded from `.env`.
- [ ] Staff authentication hardened.
- [ ] CSRF protection on all AJAX routes.
- [ ] Static assets served with caching headers.
- [ ] Database query optimisation (`select_related`).
- [ ] Billing models, views, URLs, and templates created.
- [ ] Payment provider SDK integrated and sandbox‑tested.
- [ ] Comprehensive test suite (`coverage ≥ 80%`).
- [ ] Logging and error monitoring configured.
- [ ] Documentation added (`README.md` section for billing setup).

---
*Feel free to ask for any of the above items to be implemented step‑by‑step, or to dive deeper into a particular recommendation.*