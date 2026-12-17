# Copyright (c) 2026, Sagar Memane and contributors
# See license.txt

import frappe
from frappe.tests import IntegrationTestCase


class TestWebPushSettings(IntegrationTestCase):
	def test_auto_generates_vapid_keys(self):
		settings = frappe.get_single("Web Push Settings")
		settings.vapid_email = "mailto:ops@example.com"
		settings.save()
		self.assertTrue(settings.vapid_public_key)
		self.assertTrue(settings.get_password("vapid_private_key"))

	def test_validates_vapid_subject_scheme(self):
		settings = frappe.get_single("Web Push Settings")
		settings.vapid_email = "invalid-subject"
		self.assertRaises(frappe.ValidationError, settings.save)
