// Copyright (c) 2026, Sagar Memane and contributors
// For license information, please see license.txt

frappe.ui.form.on("Web Push Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Send Test Push to Me"), () => {
			frappe.call({
				method: "frappe_pulse.api.send_test_notification",
				type: "POST",
				freeze: true,
				callback(r) {
					if (r.message) {
						frappe.show_alert({
							message: __(
								"Sent to {0} device(s), failed: {1}",
								[r.message.sent, r.message.failed]
							),
							indicator: r.message.sent > 0 ? "green" : "orange",
						});
					}
				},
			});
		});

		frm.add_custom_button(__("Regenerate VAPID Keys"), () => {
			frappe.confirm(
				__(
					"Regenerating VAPID keys will invalidate existing device subscriptions. Users will need to re-enable notifications. Continue?"
				),
				() => {
					frappe.call({
						method: "frappe_pulse.api.regenerate_vapid_keys",
						type: "POST",
						freeze: true,
						callback() {
							frm.reload_doc();
							frappe.show_alert({
								message: __("New VAPID keys generated"),
								indicator: "green",
							});
						},
					});
				}
			);
		});
	},
});
