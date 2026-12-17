# Copyright (c) 2026, Sagar Memane and contributors
# For license information, please see license.txt

import hashlib

from frappe.model.document import Document


class WebPushSubscription(Document):
	def before_validate(self):
		if self.endpoint:
			self.endpoint_hash = hashlib.sha256(self.endpoint.encode("utf-8")).hexdigest()
