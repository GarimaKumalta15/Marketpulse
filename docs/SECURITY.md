# Security notes

Implemented: password hashing (werkzeug), CSRF tokens on every POST (forms and JSON API), HttpOnly + SameSite=Lax session cookies (Secure in production), `SECRET_KEY` required in production, security headers (CSP, X-Frame-Options, nosniff, Referrer-Policy), login throttling (5 failures / 5 minutes per IP), password policy (8+ characters with letter and number), server-side validation of prices, stock, PIN, payment method and quantities, role checks on every portal route (tested), local-only `next` redirects, only verified buyers can review, upload size limit (8 MB) and image re-encoding, parameterised SQL everywhere.

Known limitations (be upfront about these in an interview):
- Login throttling is in-memory and per process; behind several workers use Redis or a reverse-proxy limit.
- Logout is a GET link (low risk); no email verification, password reset or MFA.
- The CSP allows inline scripts because pages embed small scripts; a stricter CSP would need nonces.
- Payments are a mock. No PCI scope, no real card data is ever handled.
- SQLite is single-writer: fine for a demo, replace with PostgreSQL for real traffic.
