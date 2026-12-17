# Copyright (c) 2026, Sagar Memane and contributors
# See license.txt

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, now_datetime

from frappe_pulse.services.push import (
	_is_duplicate_push,
	deactivate_subscription,
	prune_inactive_subscriptions,
	upsert_subscription,
)

IGNORE_TEST_RECORD_DEPENDENCIES = ["User"]


class TestWebPushSubscription(IntegrationTestCase):
	def test_upsert_and_deactivate_subscription(self):
		endpoint = "https://fcm.googleapis.com/fcm/send/frappe-pulse-test-123"
		sub_payload = {
			"endpoint": endpoint,
			"keys": {"p256dh": "test-p256dh-key", "auth": "test-auth-secret"},
		}
		name = upsert_subscription("Administrator", sub_payload, user_agent="TestBrowser/1.0")
		self.assertTrue(frappe.db.exists("Web Push Subscription", name))

		# Upserting same endpoint updates instead of duplicating
		name_again = upsert_subscription("Administrator", sub_payload, user_agent="TestBrowser/2.0")
		self.assertEqual(name, name_again)

		self.assertTrue(deactivate_subscription("Administrator", endpoint))
		self.assertEqual(frappe.db.get_value("Web Push Subscription", name, "is_active"), 0)

	def test_dedupe_window(self):
		self.assertFalse(_is_duplicate_push("Administrator", "ToDo", "TD-DEDUPE-001"))
		self.assertTrue(_is_duplicate_push("Administrator", "ToDo", "TD-DEDUPE-001"))

	def test_prune_inactive_subscriptions(self):
		endpoint = "https://fcm.googleapis.com/fcm/send/frappe-pulse-stale-456"
		name = upsert_subscription(
			"Administrator",
			{"endpoint": endpoint, "keys": {"p256dh": "k1", "auth": "a1"}},
		)
		deactivate_subscription("Administrator", endpoint)
		old_ts = add_days(now_datetime(), -45)
		frappe.db.set_value("Web Push Subscription", name, "modified", old_ts, update_modified=False)

		removed = prune_inactive_subscriptions(days=30)
		self.assertGreaterEqual(removed, 1)
		self.assertFalse(frappe.db.exists("Web Push Subscription", name))
