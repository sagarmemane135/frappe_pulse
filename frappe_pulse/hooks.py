app_name = "frappe_pulse"
app_title = "Frappe Pulse"
app_publisher = "Sagar Memane"
app_description = (
	"Publish Frappe/ERPNext Desk as a Progressive Web App with native Web Push notifications for all ERP and HRMS alerts"
)
app_email = "admin@example.com"
app_license = "mit"

# Auto-hashed esbuild bundle included on Desk and Web (login) pages
app_include_js = "frappe_pulse.bundle.js"
web_include_js = "frappe_pulse.bundle.js"

# Auto-initialize Web Push Settings + VAPID keys on install
after_install = "frappe_pulse.install.after_install"

# Forward all Frappe/ERPNext Notification Log & HRMS PWA Notification entries to Web Push
doc_events = {
	"Notification Log": {
		"after_insert": "frappe_pulse.services.push.on_notification_log_insert",
	},
	"PWA Notification": {
		"after_insert": "frappe_pulse.services.push.on_pwa_notification_insert",
	},
}

# Daily cleanup of inactive subscriptions older than 30 days
scheduler_events = {
	"daily": [
		"frappe_pulse.services.push.prune_inactive_subscriptions",
	]
}
