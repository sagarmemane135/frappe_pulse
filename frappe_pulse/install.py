# Copyright (c) 2026, Sagar Memane and contributors
# For license information, please see license.txt

import frappe

from frappe_pulse.services.push import generate_vapid_keypair


def after_install():
	"""Initialize Web Push Settings with a fresh VAPID keypair on app install."""
	settings = frappe.get_single("Web Push Settings")
	settings.enabled = 1
	settings.respect_user_notification_settings = 1
	if not settings.vapid_email:
		settings.vapid_email = "mailto:admin@example.com"
	if not settings.vapid_public_key or not settings.vapid_private_key:
		public_key, private_key = generate_vapid_keypair()
		settings.vapid_public_key = public_key
		settings.vapid_private_key = private_key
	settings.save(ignore_permissions=True)
