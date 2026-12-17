# Copyright (c) 2026, Sagar Memane and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from frappe_pulse.services.push import generate_vapid_keypair


class WebPushSettings(Document):
	def validate(self):
		if self.vapid_email and not (
			self.vapid_email.startswith("mailto:") or self.vapid_email.startswith("https://")
		):
			frappe.throw(_("VAPID Subject must start with 'mailto:' or 'https://'"))

		if not self.vapid_public_key or not self.vapid_private_key:
			public_key, private_key = generate_vapid_keypair()
			self.vapid_public_key = public_key
			self.vapid_private_key = private_key
