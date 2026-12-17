# Copyright (c) 2026, Sagar Memane and contributors
# For license information, please see license.txt

import json

import frappe
from frappe.utils.response import Response

from frappe_pulse.services.push import get_branding

SERVICE_WORKER_JS = """/* Frappe Pulse Push-Only Service Worker (no fetch caching to avoid stale assets) */

self.addEventListener("install", (event) => {
	self.skipWaiting();
});

self.addEventListener("activate", (event) => {
	event.waitUntil(self.clients.claim());
});

self.addEventListener("push", (event) => {
	let data = {
		title: "ERP Notification",
		body: "You have a new notification.",
		url: "/desk/notifications",
		icon: "/assets/frappe_pulse/icons/icon-192.png",
		badge: "/assets/frappe_pulse/icons/icon-192.png",
		tag: "frappe-pulse",
	};

	if (event.data) {
		try {
			Object.assign(data, event.data.json());
		} catch (e) {
			data.body = event.data.text();
		}
	}

	event.waitUntil(
		self.registration.showNotification(data.title, {
			body: data.body,
			icon: data.icon,
			badge: data.badge,
			tag: data.tag,
			renotify: true,
			data: { url: data.url || "/desk" },
		})
	);
});

self.addEventListener("notificationclick", (event) => {
	event.notification.close();
	const targetPath = (event.notification.data && event.notification.data.url) || "/desk";
	const targetUrl = new URL(targetPath, self.location.origin).href;

	event.waitUntil(
		self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(async (clientList) => {
			for (const client of clientList) {
				if (client.url.startsWith(self.location.origin) && "focus" in client) {
					try {
						client.postMessage({ type: "FRAPPE_PULSE_NAVIGATE", url: targetPath });
					} catch (e) {}
					try {
						if ("navigate" in client) {
							await client.navigate(targetUrl);
						}
					} catch (e) {}
					return client.focus();
				}
			}
			if (self.clients.openWindow) {
				return self.clients.openWindow(targetUrl);
			}
		})
	);
});
"""


@frappe.whitelist(allow_guest=True, methods=["GET"])
def manifest():
	"""Serve the dynamic Web App Manifest for full Frappe/ERPNext Desk PWA."""
	branding = get_branding()

	payload = {
		"id": "/desk",
		"name": branding["app_name"],
		"short_name": branding["app_short_name"],
		"description": f"{branding['app_name']} Progressive Web App",
		"start_url": "/desk",
		"scope": "/",
		"display": "standalone",
		"orientation": "any",
		"background_color": "#ffffff",
		"theme_color": branding["theme_color"],
		"icons": [
			{
				"src": branding["icon_192"],
				"sizes": "192x192",
				"type": "image/png",
				"purpose": "any maskable",
			},
			{
				"src": branding["icon_512"],
				"sizes": "512x512",
				"type": "image/png",
				"purpose": "any maskable",
			},
		],
	}

	response = Response(json.dumps(payload), status=200, mimetype="application/manifest+json")
	response.headers["Cache-Control"] = "no-cache"
	return response


@frappe.whitelist(allow_guest=True, methods=["GET"])
def service_worker():
	"""Serve the root-scoped push-only service worker."""
	response = Response(
		SERVICE_WORKER_JS,
		status=200,
		mimetype="application/javascript; charset=utf-8",
	)
	response.headers["Service-Worker-Allowed"] = "/"
	response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
	return response
