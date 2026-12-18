# Copyright (c) 2026, Sagar Memane and contributors
# For license information, please see license.txt

import base64
import hashlib
import json

import frappe
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from frappe.utils import add_days, cstr, now_datetime, strip_html
from pywebpush import WebPushException, webpush

DEFAULT_ICON_192 = "/assets/frappe_pulse/icons/icon-192.png"
DEFAULT_ICON_512 = "/assets/frappe_pulse/icons/icon-512.png"
DEDUPE_TTL_SECONDS = 10


def _b64url(data: bytes) -> str:
	return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def generate_vapid_keypair() -> tuple[str, str]:
	"""Generate a P-256 VAPID keypair as URL-safe base64 (public, private)."""
	private_key = ec.generate_private_key(ec.SECP256R1())
	public_bytes = private_key.public_key().public_bytes(
		encoding=serialization.Encoding.X962,
		format=serialization.PublicFormat.UncompressedPoint,
	)
	private_bytes = private_key.private_numbers().private_value.to_bytes(32, byteorder="big")
	return _b64url(public_bytes), _b64url(private_bytes)


def is_push_enabled() -> bool:
	return bool(frappe.db.get_single_value("Web Push Settings", "enabled"))


def get_branding() -> dict:
	"""Return PWA branding fields from Web Push Settings with safe defaults."""
	settings = frappe.get_single("Web Push Settings")
	return {
		"app_name": settings.app_name or "ERPNext",
		"app_short_name": settings.app_short_name or "ERP",
		"theme_color": settings.theme_color or "#171717",
		"icon_192": settings.icon_192 or DEFAULT_ICON_192,
		"icon_512": settings.icon_512 or DEFAULT_ICON_512,
	}


def get_vapid_settings() -> dict:
	settings = frappe.get_single("Web Push Settings")
	if not settings.vapid_public_key or not settings.vapid_private_key:
		public_key, private_key = generate_vapid_keypair()
		settings.vapid_public_key = public_key
		settings.vapid_private_key = private_key
		if not settings.vapid_email:
			settings.vapid_email = "mailto:admin@example.com"
		settings.save(ignore_permissions=True)
		frappe.db.commit()  # nosemgrep

	return {
		"enabled": bool(settings.enabled),
		"public_key": settings.vapid_public_key,
		"private_key": settings.get_password("vapid_private_key"),
		"vapid_email": settings.vapid_email or "mailto:admin@example.com",
		"icon_192": settings.icon_192 or DEFAULT_ICON_192,
	}


def _is_user_notification_enabled(user: str) -> bool:
	"""Check user's Notification Settings if configured to respect user preferences."""
	respect = frappe.db.get_single_value("Web Push Settings", "respect_user_notification_settings")
	if not respect:
		return True
	user_enabled = frappe.db.get_value("Notification Settings", user, "enabled")
	if user_enabled is None:
		return True
	return bool(user_enabled)


def _is_duplicate_push(user: str, doctype: str | None, docname: str | None) -> bool:
	"""Prevent duplicate pushes within a short window for the same (user, doctype, docname)."""
	if not doctype or not docname:
		return False
	cache_key = f"frappe_pulse:dedupe:{user}:{doctype}:{docname}"
	if frappe.cache.get_value(cache_key):
		return True
	frappe.cache.set_value(cache_key, 1, expires_in_sec=DEDUPE_TTL_SECONDS)
	return False


def upsert_subscription(user: str, subscription: dict, user_agent: str | None = None) -> str:
	"""Create or reactivate a Web Push Subscription for a user/device."""
	endpoint = (subscription.get("endpoint") or "").strip()
	keys = subscription.get("keys") or {}
	p256dh = (keys.get("p256dh") or "").strip()
	auth = (keys.get("auth") or "").strip()

	if not endpoint or not p256dh or not auth:
		frappe.throw("Invalid push subscription payload")

	endpoint_hash = hashlib.sha256(endpoint.encode("utf-8")).hexdigest()
	existing = frappe.db.get_value("Web Push Subscription", {"endpoint_hash": endpoint_hash}, "name")

	if existing:
		doc = frappe.get_doc("Web Push Subscription", existing)
		doc.user = user
		doc.endpoint = endpoint
		doc.p256dh = p256dh
		doc.auth = auth
		doc.is_active = 1
		if user_agent:
			doc.user_agent = user_agent[:140]
		doc.save(ignore_permissions=True)
		return doc.name

	doc = frappe.get_doc(
		{
			"doctype": "Web Push Subscription",
			"user": user,
			"endpoint": endpoint,
			"endpoint_hash": endpoint_hash,
			"p256dh": p256dh,
			"auth": auth,
			"user_agent": (user_agent or "")[:140],
			"is_active": 1,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def deactivate_subscription(user: str, endpoint: str) -> bool:
	endpoint_hash = hashlib.sha256(endpoint.strip().encode("utf-8")).hexdigest()
	name = frappe.db.get_value(
		"Web Push Subscription",
		{"endpoint_hash": endpoint_hash, "user": user},
		"name",
	)
	if not name:
		return False
	frappe.db.set_value("Web Push Subscription", name, "is_active", 0)
	return True


def _build_notification_url(doc) -> str:
	if getattr(doc, "link", None):
		return doc.link
	if doc.document_type and doc.document_name:
		slug = frappe.scrub(doc.document_type).replace("_", "-")
		url = f"/desk/{slug}/{doc.document_name}"
		if getattr(doc, "source_doctype", None) and getattr(doc, "source_name", None):
			anchor = f"{frappe.scrub(doc.source_doctype)}-{doc.source_name}"
			url = f"{url}#{anchor}"
		return url
	return "/desk/notifications"


def on_notification_log_insert(doc, method=None):
	"""doc_events hook on Notification Log.after_insert (all Frappe/ERPNext alerts)."""
	if not doc.for_user or not is_push_enabled():
		return

	if not _is_user_notification_enabled(doc.for_user):
		return

	if not frappe.db.exists("Web Push Subscription", {"user": doc.for_user, "is_active": 1}):
		return

	if _is_duplicate_push(doc.for_user, doc.document_type, doc.document_name):
		return

	title = strip_html(cstr(doc.title or doc.subject or "ERP Notification")).strip()
	body = strip_html(cstr(doc.description or doc.email_content or "")).strip()
	if not body and doc.document_type and doc.document_name:
		body = f"{doc.document_type}: {doc.document_name}"

	frappe.enqueue(
		"frappe_pulse.services.push.send_push_to_user",
		queue="short",
		enqueue_after_commit=True,
		user=doc.for_user,
		title=title[:120],
		body=body[:500],
		url=_build_notification_url(doc),
		tag=doc.name,
	)


def on_pwa_notification_insert(doc, method=None):
	"""doc_events hook on HRMS PWA Notification.after_insert (Leave/Expense/Shift alerts)."""
	if not doc.to_user or not is_push_enabled():
		return

	if not _is_user_notification_enabled(doc.to_user):
		return

	if not frappe.db.exists("Web Push Subscription", {"user": doc.to_user, "is_active": 1}):
		return

	if _is_duplicate_push(doc.to_user, doc.reference_document_type, doc.reference_document_name):
		return

	title = strip_html(cstr(doc.reference_document_type or "HR Notification")).strip()
	body = strip_html(cstr(doc.message or "")).strip()
	url = "/desk/notifications"
	if doc.reference_document_type and doc.reference_document_name:
		slug = frappe.scrub(doc.reference_document_type).replace("_", "-")
		url = f"/desk/{slug}/{doc.reference_document_name}"

	frappe.enqueue(
		"frappe_pulse.services.push.send_push_to_user",
		queue="short",
		enqueue_after_commit=True,
		user=doc.to_user,
		title=title[:120],
		body=body[:500],
		url=url,
		tag=doc.name,
	)


def send_push_to_user(
	user: str,
	title: str,
	body: str,
	url: str = "/desk",
	icon: str | None = None,
	tag: str | None = None,
) -> dict:
	"""Deliver a Web Push notification to all active devices of a user."""
	config = get_vapid_settings()
	if not config["enabled"]:
		return {"sent": 0, "failed": 0}

	icon_url = icon or config["icon_192"]

	subscriptions = frappe.get_all(
		"Web Push Subscription",
		filters={"user": user, "is_active": 1},
		fields=["name", "endpoint", "p256dh", "auth"],
	)

	payload = json.dumps(
		{
			"title": title,
			"body": body,
			"url": url,
			"icon": icon_url,
			"badge": icon_url,
			"tag": tag or "frappe-pulse",
		}
	)

	sent = 0
	failed = 0

	for sub in subscriptions:
		subscription_info = {
			"endpoint": sub.endpoint,
			"keys": {
				"p256dh": sub.p256dh,
				"auth": sub.auth,
			},
		}
		try:
			webpush(
				subscription_info=subscription_info,
				data=payload,
				vapid_private_key=config["private_key"],
				vapid_claims={"sub": config["vapid_email"]},
				ttl=86400,
				timeout=5,
			)
			frappe.db.set_value(
				"Web Push Subscription",
				sub.name,
				"last_notified_on",
				now_datetime(),
				update_modified=False,
			)
			sent += 1
		except WebPushException as exc:
			failed += 1
			response = getattr(exc, "response", None)
			status_code = getattr(response, "status_code", None)
			response_text = getattr(response, "text", "") or ""
			if status_code in (404, 410) or "VapidPkHashMismatch" in response_text:
				frappe.db.set_value("Web Push Subscription", sub.name, "is_active", 0)
			else:
				frappe.log_error(
					title=f"Frappe Pulse: Web Push failed for {user}",
					message=f"Subscription: {sub.name}\nStatus: {status_code}\nError: {exc}",
				)
		except Exception:
			failed += 1
			frappe.log_error(
				title=f"Frappe Pulse: Unexpected push error for {user}",
				message=frappe.get_traceback(),
			)

	return {"sent": sent, "failed": failed}


def prune_inactive_subscriptions(days: int = 30) -> int:
	"""Scheduled daily job: remove inactive push subscriptions older than `days`."""
	cutoff = add_days(now_datetime(), -days)
	stale = frappe.get_all(
		"Web Push Subscription",
		filters={"is_active": 0, "modified": ("<", cutoff)},
		pluck="name",
	)
	for name in stale:
		frappe.delete_doc("Web Push Subscription", name, ignore_permissions=True)
	return len(stale)
