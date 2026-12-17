# Frappe Pulse

Publish the entire **Frappe / ERPNext Desk (v16+)** as an installable **Progressive Web App (PWA)** with **standards-based Web Push notifications (VAPID)** for all ERP and HRMS alerts — no Firebase project or external relay server required.

## Features

- **Full Desk PWA:** Dynamic `manifest.webmanifest` + root-scoped, push-only Service Worker (zero fetch caching — no stale assets after `bench build`, no conflict with `/hrms` PWA).
- **All ERP & HRMS Notifications:** Hooks both `Notification Log` (assignments, `@mentions`, comments, shares, workflows, custom Notification rules) and HRMS `PWA Notification` (Leave Applications, Expense Claims, Shift Requests).
- **Direct Web Push (RFC 8291 / VAPID):** Self-hosted via `pywebpush` with auto-generated P-256 VAPID keys. Works on Android Chrome, Desktop browsers, and iOS 16.4+ installed PWAs.
- **Native Frappe v16 Mobile UI:**
  - **Profile → Settings:** Inline **Push Notifications (`On`/`Off`)** row directly below **Theme**.
  - **Notifications Tab:** Circular bell toggle button + once-per-day **Enable** prompt when push is off.
  - **Desktop:** Accessible from the Sidebar / Dock user menu.
- **Production Hardened:**
  - Async delivery via `frappe.enqueue(..., enqueue_after_commit=True)`.
  - Respects each user's Frappe `Notification Settings` (`enabled`).
  - 10-second Redis deduplication per `(user, doctype, docname)`.
  - Auto-deactivates expired (`404`/`410`) endpoints + daily scheduled pruning of inactive subscriptions older than 30 days.
  - Custom 192×192 and 512×512 app icon uploads in **Web Push Settings**.

## Installation

```bash
bench get-app https://github.com/sagarmemane135/frappe_pulse.git
bench --site <your-site> install-app frappe_pulse
bench build --app frappe_pulse
bench --site <your-site> clear-cache
```

## Production Setup

1. Open **Web Push Settings** in Desk:
   - Set **VAPID Subject** to your real ops contact (`mailto:ops@yourdomain.com`).
   - Optionally customize **PWA Name**, **PWA Short Name**, **Theme Color**, and upload **192×192** / **512×512** PNG icons.
2. Ensure your site is served over **HTTPS** and your reverse proxy preserves the `Service-Worker-Allowed: /` response header on `/api/method/frappe_pulse.pwa.service_worker`.
3. Use **Send Test Push to Me** in **Web Push Settings** (System Manager only) to verify delivery.

## License

MIT
