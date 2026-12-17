# Copyright (c) 2026, Sagar Memane and contributors
# For license information, please see license.txt

import json

import frappe
from frappe import _

from frappe_pulse.services.push import (
	deactivate_subscription,
	generate_vapid_keypair,
	get_branding,
	get_vapid_settings,
	send_push_to_user,
	upsert_subscription,
)


@frappe.whitelist()
def get_push_config() -> dict:
	"""Return public VAPID key, branding, and subscription count for the logged-in user."""
	config = get_vapid_settings()
	branding = get_branding()
	active_count = frappe.db.count(
		"Web Push Subscription",
		{"user": frappe.session.user, "is_active": 1},
	)
	return {
		"enabled": config["enabled"],
		"vapid_public_key": config["public_key"] if config["enabled"] else "",
		"active_devices": active_count,
		"theme_color": branding["theme_color"],
		"icon_192": branding["icon_192"],
	}


@frappe.whitelist(methods=["POST"])
def subscribe(subscription: str | dict) -> dict:
	"""Register or update the current user's browser/phone push subscription."""
	if isinstance(subscription, str):
		subscription = json.loads(subscription)

	user_agent = frappe.get_request_header("User-Agent") if frappe.request else None
	name = upsert_subscription(
		user=frappe.session.user,
		subscription=subscription,
		user_agent=user_agent,
	)
	return {"success": True, "subscription": name}


@frappe.whitelist(methods=["POST"])
def unsubscribe(endpoint: str) -> dict:
	"""Deactivate the given endpoint for the logged-in user."""
	removed = deactivate_subscription(user=frappe.session.user, endpoint=endpoint)
	return {"success": removed}


@frappe.whitelist(methods=["POST"])
def send_test_notification() -> dict:
	"""Send a test push notification to all active devices of the logged-in user (System Manager)."""
	frappe.only_for("System Manager")
	return send_push_to_user(
		user=frappe.session.user,
		title=_("Frappe Pulse Active"),
		body=_("All your ERPNext and HRMS notifications will now arrive on this device."),
		url="/desk/notifications",
		tag="frappe-pulse-test",
	)


@frappe.whitelist(methods=["POST"])
def regenerate_vapid_keys() -> dict:
	"""Generate a fresh VAPID keypair (System Manager only)."""
	frappe.only_for("System Manager")
	public_key, private_key = generate_vapid_keypair()
	settings = frappe.get_single("Web Push Settings")
	settings.vapid_public_key = public_key
	settings.vapid_private_key = private_key
	settings.save(ignore_permissions=True)
	return {"success": True, "vapid_public_key": public_key}
