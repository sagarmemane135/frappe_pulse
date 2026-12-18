// Copyright (c) 2026, Sagar Memane and contributors
// For license information, please see license.txt

(() => {
	const MANIFEST_URL = "/api/method/frappe_pulse.pwa.manifest";
	const SW_URL = "/api/method/frappe_pulse.pwa.service_worker";
	const DEFAULT_ICON_URL = "/assets/frappe_pulse/icons/icon-192.png";
	const DAILY_PROMPT_KEY = "frappe_pulse_notif_prompt_date";

	const BELL_ON_SVG = `<svg width="16" height="16" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"></path><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"></path></svg>`;
	const BELL_OFF_SVG = `<svg width="16" height="16" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8.7 3A6 6 0 0 1 18 8a21.3 21.3 0 0 0 .6 5"></path><path d="M17 17H3s3-2 3-9a4.67 4.67 0 0 1 .3-1.7"></path><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"></path><path d="m2 2 20 20"></path></svg>`;

	let swRegistration = null;
	let toggling = false;
	let dailyPromptCheckedThisSession = false;

	function todayKey() {
		const d = new Date();
		const m = String(d.getMonth() + 1).padStart(2, "0");
		const day = String(d.getDate()).padStart(2, "0");
		return `${d.getFullYear()}-${m}-${day}`;
	}

	function injectPwaHeadTags(themeColor = "#171717", iconUrl = DEFAULT_ICON_URL) {
		if (!document.querySelector('link[rel="manifest"]')) {
			const manifestLink = document.createElement("link");
			manifestLink.rel = "manifest";
			manifestLink.href = MANIFEST_URL;
			document.head.appendChild(manifestLink);
		}

		const metas = [
			["name", "theme-color", themeColor],
			["name", "mobile-web-app-capable", "yes"],
			["name", "apple-mobile-web-app-capable", "yes"],
			["name", "apple-mobile-web-app-status-bar-style", "default"],
		];

		metas.forEach(([attr, key, content]) => {
			let meta = document.querySelector(`meta[${attr}="${key}"]`);
			if (!meta) {
				meta = document.createElement("meta");
				meta.setAttribute(attr, key);
				document.head.appendChild(meta);
			}
			meta.content = content;
		});

		let appleIcon = document.querySelector('link[rel="apple-touch-icon"]');
		if (!appleIcon) {
			appleIcon = document.createElement("link");
			appleIcon.rel = "apple-touch-icon";
			document.head.appendChild(appleIcon);
		}
		appleIcon.href = iconUrl;
	}

	function urlBase64ToUint8Array(base64String) {
		const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
		const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
		const rawData = window.atob(base64);
		const outputArray = new Uint8Array(rawData.length);
		for (let i = 0; i < rawData.length; ++i) {
			outputArray[i] = rawData.charCodeAt(i);
		}
		return outputArray;
	}

	async function registerServiceWorker() {
		if (!("serviceWorker" in navigator)) return null;
		try {
			swRegistration = await navigator.serviceWorker.register(SW_URL, { scope: "/" });
			return swRegistration;
		} catch (err) {
			console.warn("[frappe_pulse] Service worker registration failed:", err);
			return null;
		}
	}

	async function getPushConfig() {
		const r = await frappe.call({ method: "frappe_pulse.api.get_push_config" });
		const cfg = r.message || { enabled: false, vapid_public_key: "", active_devices: 0 };
		if (cfg.theme_color || cfg.icon_192) {
			injectPwaHeadTags(cfg.theme_color || "#171717", cfg.icon_192 || DEFAULT_ICON_URL);
		}
		return cfg;
	}

	async function isCurrentDeviceSubscribed() {
		try {
			if (!("serviceWorker" in navigator) || !("PushManager" in window)) return false;
			const reg = swRegistration || (await navigator.serviceWorker.getRegistration("/"));
			return !!(reg && (await reg.pushManager.getSubscription()));
		} catch {
			return false;
		}
	}

	function getIslandShadowRoot(pageId) {
		const pageEl = document.getElementById(pageId);
		if (!pageEl) return null;
		const host = pageEl.querySelector(".frappe-island");
		return (host && host.shadowRoot) || null;
	}

	function removeDailyNotificationPrompt() {
		const notifRoot = getIslandShadowRoot("page-notifications");
		const el = notifRoot && notifRoot.querySelector('[data-frappe-pulse-daily-prompt="1"]');
		if (el) el.remove();
	}

	function updateProfileRowStatus(subscribed) {
		const profileRoot = getIslandShadowRoot("page-profile");
		if (profileRoot) {
			const statusEl = profileRoot.querySelector(
				'[data-frappe-pulse-row="1"] [data-frappe-pulse-status]'
			);
			if (statusEl) {
				statusEl.textContent = subscribed ? __("On") : __("Off");
			}
		}

		const notifRoot = getIslandShadowRoot("page-notifications");
		if (notifRoot) {
			const bellBtn = notifRoot.querySelector('[data-frappe-pulse-bell-btn="1"]');
			if (bellBtn) {
				bellBtn.innerHTML = subscribed
					? `${BELL_ON_SVG}<span style="position:absolute;top:5px;right:5px;width:6px;height:6px;border-radius:50%;background:#16a34a;"></span>`
					: BELL_OFF_SVG;
				bellBtn.setAttribute(
					"aria-label",
					subscribed ? __("Push Notifications On") : __("Enable Push Notifications")
				);
				bellBtn.setAttribute(
					"title",
					subscribed
						? __("Push Notifications: On (tap to turn off)")
						: __("Enable Push Notifications")
				);
			}
		}

		if (subscribed) {
			removeDailyNotificationPrompt();
		}
	}

	async function enablePushNotifications({ silent = false } = {}) {
		if (!("Notification" in window) || !("PushManager" in window)) {
			if (!silent) {
				frappe.show_alert({
					message: __(
						"Install this app to your Home Screen to enable push notifications."
					),
					indicator: "orange",
				});
			}
			return false;
		}

		const config = await getPushConfig();
		if (!config.enabled || !config.vapid_public_key) {
			if (!silent) {
				frappe.show_alert({
					message: __("Push notifications are currently disabled."),
					indicator: "orange",
				});
			}
			return false;
		}

		const permission =
			Notification.permission === "granted"
				? "granted"
				: silent
				? Notification.permission
				: await Notification.requestPermission();

		if (permission !== "granted") {
			if (!silent) {
				frappe.show_alert({
					message: __("Notification permission was not granted."),
					indicator: "orange",
				});
			}
			return false;
		}

		const reg = swRegistration || (await registerServiceWorker());
		if (!reg) return false;

		await navigator.serviceWorker.ready;

		const expectedKey = urlBase64ToUint8Array(config.vapid_public_key);
		let sub = await reg.pushManager.getSubscription();
		if (sub && sub.options && sub.options.applicationServerKey) {
			const currentKey = new Uint8Array(sub.options.applicationServerKey);
			const keyMatches =
				currentKey.length === expectedKey.length &&
				currentKey.every((byte, idx) => byte === expectedKey[idx]);
			if (!keyMatches) {
				await sub.unsubscribe();
				sub = null;
			}
		}
		if (!sub) {
			sub = await reg.pushManager.subscribe({
				userVisibleOnly: true,
				applicationServerKey: expectedKey,
			});
		}

		await frappe.call({
			method: "frappe_pulse.api.subscribe",
			type: "POST",
			args: { subscription: JSON.stringify(sub.toJSON()) },
		});

		updateProfileRowStatus(true);
		if (!silent && window.innerWidth >= 768) {
			frappe.show_alert({
				message: __("Push notifications enabled on this browser."),
				indicator: "green",
			});
		}
		return true;
	}

	async function disablePushNotifications({ silent = false } = {}) {
		const reg = swRegistration || (await navigator.serviceWorker.getRegistration("/"));
		if (!reg) return false;
		const sub = await reg.pushManager.getSubscription();
		if (sub) {
			await frappe.call({
				method: "frappe_pulse.api.unsubscribe",
				type: "POST",
				args: { endpoint: sub.endpoint },
			});
			await sub.unsubscribe();
		}
		updateProfileRowStatus(false);
		if (!silent && window.innerWidth >= 768) {
			frappe.show_alert({
				message: __("Push notifications disabled on this browser."),
				indicator: "orange",
			});
		}
		return true;
	}

	async function togglePushNotifications() {
		if (toggling) return;
		toggling = true;
		try {
			const subscribed = await isCurrentDeviceSubscribed();
			if (subscribed) {
				await disablePushNotifications();
			} else {
				await enablePushNotifications();
			}
		} finally {
			toggling = false;
		}
	}

	function patchFrappeV16UserMenu() {
		if (!window.frappe || !frappe.ui || !frappe.ui.Sidebar) return;
		const proto = frappe.ui.Sidebar.prototype;
		if (proto._frappe_pulse_patched) return;
		proto._frappe_pulse_patched = true;

		const originalUserMenuOptions = proto.user_menu_options;
		proto.user_menu_options = function () {
			const groups = originalUserMenuOptions.call(this);
			if (Array.isArray(groups) && groups.length > 0 && Array.isArray(groups[0].options)) {
				const alreadyAdded = groups[0].options.some((o) => o.name === "frappe-pulse-push");
				if (!alreadyAdded) {
					groups[0].options.push({
						name: "frappe-pulse-push",
						label: __("Push Notifications"),
						icon: "bell",
						condition: () => window.innerWidth >= 768,
						onclick: () => togglePushNotifications(),
					});
				}
			}
			return groups;
		};

		if (window.frappe.app && frappe.app.sidebar) {
			try {
				frappe.app.sidebar.setup_user_menu();
				if (frappe.app.sidebar.dock) {
					frappe.app.sidebar.dock.setup_user_menu();
				}
			} catch (err) {
				console.warn("[frappe_pulse] Could not refresh existing user menu:", err);
			}
		}
	}

	function createMobileProfilePushRow() {
		const btn = document.createElement("button");
		btn.type = "button";
		btn.className = "block w-full text-left transition active:bg-surface-gray-2";
		btn.setAttribute("data-frappe-pulse-row", "1");
		btn.innerHTML = `
			<span class="flex min-h-14 w-full items-stretch">
				<span class="flex w-14 shrink-0 items-center justify-center py-3">
					<svg class="size-5 text-ink-gray-8" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
						<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"></path>
						<path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"></path>
					</svg>
				</span>
				<span class="relative flex min-w-0 flex-1 items-center gap-3 py-3 pr-4">
					<span class="pointer-events-none absolute left-0 right-4 top-0 border-t" aria-hidden="true"></span>
					<span class="min-w-0 flex-1 truncate text-lg text-ink-gray-9">${__("Push Notifications")}</span>
					<span class="max-w-[50%] shrink-0 truncate text-md text-ink-gray-5" data-frappe-pulse-status></span>
				</span>
			</span>
		`;
		btn.addEventListener("click", togglePushNotifications);
		return btn;
	}

	function mountBelowThemeInMobileProfile() {
		const shadowRoot = getIslandShadowRoot("page-profile");
		if (!shadowRoot) return;
		if (shadowRoot.querySelector('[data-frappe-pulse-row="1"]')) return;

		const themeLabel = __("Theme");
		const buttons = shadowRoot.querySelectorAll("button");
		for (const b of buttons) {
			const labelSpan = b.querySelector("span.text-lg.text-ink-gray-9");
			if (labelSpan && labelSpan.textContent.trim() === themeLabel) {
				const row = createMobileProfilePushRow();
				b.insertAdjacentElement("afterend", row);
				isCurrentDeviceSubscribed().then(updateProfileRowStatus);
				break;
			}
		}
	}

	function mountNotificationBellIcon() {
		const shadowRoot = getIslandShadowRoot("page-notifications");
		if (!shadowRoot) return;
		if (shadowRoot.querySelector('[data-frappe-pulse-bell-btn="1"]')) return;

		const topBar = shadowRoot.querySelector(".mb-3.flex.items-center.justify-between");
		if (!topBar) return;

		const btn = document.createElement("button");
		btn.type = "button";
		btn.setAttribute("data-frappe-pulse-bell-btn", "1");
		btn.style.cssText = [
			"position:relative",
			"display:inline-flex",
			"align-items:center",
			"justify-content:center",
			"width:32px",
			"height:32px",
			"flex-shrink:0",
			"border-radius:999px",
			"background:var(--surface-gray-2, #f3f3f3)",
			"color:var(--ink-gray-8, #1f2937)",
			"border:none",
			"cursor:pointer",
		].join(";");
		btn.innerHTML = BELL_OFF_SVG;
		btn.addEventListener("click", async () => {
			dailyPromptCheckedThisSession = true;
			removeDailyNotificationPrompt();
			await togglePushNotifications();
		});

		topBar.appendChild(btn);
		isCurrentDeviceSubscribed().then(updateProfileRowStatus);
	}

	async function maybeMountDailyNotificationPrompt() {
		mountNotificationBellIcon();
		if (dailyPromptCheckedThisSession) return;
		if (!window.isSecureContext) return;
		if (!("Notification" in window) || !("PushManager" in window)) return;
		if (Notification.permission === "denied") return;
		if (localStorage.getItem(DAILY_PROMPT_KEY) === todayKey()) return;

		const shadowRoot = getIslandShadowRoot("page-notifications");
		if (!shadowRoot) return;
		if (shadowRoot.querySelector('[data-frappe-pulse-daily-prompt="1"]')) return;

		const topBar = shadowRoot.querySelector(".mb-3.flex.items-center.justify-between");
		if (!topBar) return;

		dailyPromptCheckedThisSession = true;

		const subscribed = await isCurrentDeviceSubscribed();
		if (subscribed) return;
		if (shadowRoot.querySelector('[data-frappe-pulse-daily-prompt="1"]')) return;

		const card = document.createElement("div");
		card.setAttribute("data-frappe-pulse-daily-prompt", "1");
		card.style.cssText = [
			"margin:0 16px 12px 16px",
			"padding:12px 14px",
			"border-radius:12px",
			"background:var(--surface-gray-1, #f8f8f8)",
			"border:1px solid var(--outline-gray-1, rgba(0,0,0,0.08))",
			"display:flex",
			"align-items:center",
			"justify-content:space-between",
			"gap:12px",
		].join(";");

		card.innerHTML = `
			<div style="display:flex;align-items:center;gap:10px;min-width:0;flex:1;">
				<div style="width:32px;height:32px;border-radius:999px;background:var(--surface-gray-2, #efefef);color:var(--ink-gray-8, #1f2937);display:flex;align-items:center;justify-content:center;flex-shrink:0;">
					${BELL_ON_SVG}
				</div>
				<div style="min-width:0;flex:1;">
					<div style="font-size:14px;font-weight:500;line-height:1.3;color:var(--ink-gray-9, #111827);">${__("Push notifications")}</div>
					<div style="font-size:12px;line-height:1.35;color:var(--ink-gray-5, #6b7280);margin-top:2px;">${__("Get ERP alerts on this device")}</div>
				</div>
			</div>
			<div style="display:flex;align-items:center;gap:6px;flex-shrink:0;">
				<button type="button" data-frappe-pulse-dismiss style="background:transparent;border:none;color:var(--ink-gray-5, #6b7280);font-size:13px;font-weight:500;padding:6px 8px;border-radius:8px;cursor:pointer;">
					${__("Later")}
				</button>
				<button type="button" data-frappe-pulse-enable style="background:var(--surface-gray-7, #171717);border:none;color:var(--ink-white, #ffffff);font-size:13px;font-weight:500;padding:6px 12px;border-radius:8px;cursor:pointer;">
					${__("Enable")}
				</button>
			</div>
		`;

		card.querySelector("[data-frappe-pulse-enable]").addEventListener("click", async () => {
			localStorage.setItem(DAILY_PROMPT_KEY, todayKey());
			await enablePushNotifications();
			card.remove();
		});

		card.querySelector("[data-frappe-pulse-dismiss]").addEventListener("click", () => {
			localStorage.setItem(DAILY_PROMPT_KEY, todayKey());
			card.remove();
		});

		topBar.insertAdjacentElement("afterend", card);
	}

	const observedShadows = new WeakSet();

	function watchIslandShadow(pageId, mountFn) {
		const shadowRoot = getIslandShadowRoot(pageId);
		if (!shadowRoot) return;
		if (!observedShadows.has(shadowRoot)) {
			observedShadows.add(shadowRoot);
			const shadowObserver = new MutationObserver(() => mountFn());
			shadowObserver.observe(shadowRoot, { childList: true, subtree: true });
		}
		mountFn();
	}

	function syncMobileIslands() {
		watchIslandShadow("page-profile", mountBelowThemeInMobileProfile);
		watchIslandShadow("page-notifications", maybeMountDailyNotificationPrompt);
	}

	function observeMobilePages() {
		if (!window.MutationObserver || !document.body) return;
		const observer = new MutationObserver(syncMobileIslands);
		observer.observe(document.body, { childList: true, subtree: true });
		syncMobileIslands();
		if (window.frappe && frappe.router && frappe.router.on) {
			frappe.router.on("change", () => setTimeout(syncMobileIslands, 150));
		}
	}

	function patchDeskNotificationRouteBug() {
		if (!window.frappe || typeof frappe.set_route !== "function") return;
		if (frappe.set_route._frappe_pulse_patched) return;

		const originalSetRoute = frappe.set_route.bind(frappe);
		const wrapped = function (...args) {
			if (args.length === 1 && typeof args[0] === "string" && args[0].startsWith("/desk/")) {
				const raw = args[0].slice("/desk/".length);
				const [pathPart, hashPart] = raw.split("#");
				if (hashPart) {
					frappe.route_hash = `#${hashPart}`;
				}
				const segments = pathPart
					.split("/")
					.filter(Boolean)
					.map((seg) => {
						try {
							return decodeURIComponent(seg);
						} catch {
							return seg;
						}
					});
				return originalSetRoute(...segments);
			}
			return originalSetRoute(...args);
		};
		wrapped._frappe_pulse_patched = true;
		frappe.set_route = wrapped;
	}

	injectPwaHeadTags();
	patchFrappeV16UserMenu();
	patchDeskNotificationRouteBug();

	if ("serviceWorker" in navigator) {
		navigator.serviceWorker.addEventListener("message", (event) => {
			const msg = event.data;
			if (msg && msg.type === "FRAPPE_PULSE_NAVIGATE" && msg.url) {
				if (window.frappe && msg.url.startsWith("/desk")) {
					frappe.set_route(msg.url);
				} else {
					window.location.href = msg.url;
				}
			}
		});
	}

	registerServiceWorker().then(async () => {
		if (
			window.frappe &&
			frappe.session &&
			frappe.session.user &&
			frappe.session.user !== "Guest" &&
			"Notification" in window &&
			Notification.permission === "granted"
		) {
			const ok = await enablePushNotifications({ silent: true });
			updateProfileRowStatus(ok);
		}
	});

	if (window.frappe) {
		window.frappe.pulse = {
			enable: enablePushNotifications,
			disable: disablePushNotifications,
			toggle: togglePushNotifications,
		};
	}

	document.addEventListener("DOMContentLoaded", () => {
		patchFrappeV16UserMenu();
		patchDeskNotificationRouteBug();
		observeMobilePages();
	});
	if (document.readyState !== "loading") {
		observeMobilePages();
	}
})();
