document.addEventListener("DOMContentLoaded", () => {
    const header = document.getElementById("site-header");
    const menuToggle = document.getElementById("mobile-menu-toggle");
    const mobileDrawer = document.getElementById("mobile-nav-drawer");

    // Sticky header elevation on scroll
    const updateHeaderScroll = () => {
        if (!header) return;
        header.classList.toggle("is-scrolled", window.scrollY > 12);
    };
    updateHeaderScroll();
    window.addEventListener("scroll", updateHeaderScroll, { passive: true });

    // Mobile navigation drawer toggle
    if (menuToggle && mobileDrawer) {
        const setDrawerOpen = (isOpen) => {
            mobileDrawer.hidden = !isOpen;
            menuToggle.setAttribute("aria-expanded", String(isOpen));
        };

        menuToggle.addEventListener("click", () => {
            const isCurrentlyOpen = menuToggle.getAttribute("aria-expanded") === "true";
            setDrawerOpen(!isCurrentlyOpen);
        });

        // Close drawer when a link is clicked or Escape is pressed
        mobileDrawer.querySelectorAll("a").forEach((link) => {
            link.addEventListener("click", () => setDrawerOpen(false));
        });

        document.addEventListener("keydown", (event) => {
            if (event.key === "Escape" && !mobileDrawer.hidden) {
                setDrawerOpen(false);
                menuToggle.focus();
            }
        });

        // Ensure drawer resets if viewport widens past mobile breakpoint
        window.addEventListener("resize", () => {
            if (window.innerWidth > 1080 && !mobileDrawer.hidden) {
                setDrawerOpen(false);
            }
        });
    }

    // Dismissible flash messages
    document.querySelectorAll(".alert-close").forEach((btn) => {
        btn.addEventListener("click", () => {
            const alert = btn.closest(".alert");
            if (alert) alert.remove();
        });
    });

    // Dashboard mobile/tablet sidebar drawer
    const dashSidebar = document.getElementById("dash-sidebar");
    const dashToggle = document.getElementById("dash-sidebar-toggle");
    const dashClose = document.getElementById("dash-sidebar-close");
    const dashBackdrop = document.getElementById("dash-sidebar-backdrop");

    if (dashSidebar && dashToggle && dashBackdrop) {
        const setDashSidebar = (isOpen) => {
            dashSidebar.classList.toggle("is-open", isOpen);
            dashBackdrop.hidden = !isOpen;
            dashToggle.setAttribute("aria-expanded", String(isOpen));
        };

        dashToggle.addEventListener("click", () => setDashSidebar(true));
        if (dashClose) {
            dashClose.addEventListener("click", () => setDashSidebar(false));
        }
        dashBackdrop.addEventListener("click", () => setDashSidebar(false));
        dashSidebar.querySelectorAll("a").forEach((link) => {
            link.addEventListener("click", () => {
                if (window.innerWidth <= 900) setDashSidebar(false);
            });
        });
        document.addEventListener("keydown", (event) => {
            if (event.key === "Escape" && dashSidebar.classList.contains("is-open")) {
                setDashSidebar(false);
                dashToggle.focus();
            }
        });
    }

    // Header Account Dropdown
    const accountMenu = document.getElementById("account-menu");
    const accountToggle = document.getElementById("account-menu-toggle");
    const accountDropdown = document.getElementById("account-menu-dropdown");

    if (accountMenu && accountToggle && accountDropdown) {
        const setDropdownOpen = (isOpen) => {
            accountDropdown.hidden = !isOpen;
            accountToggle.setAttribute("aria-expanded", String(isOpen));
        };

        accountToggle.addEventListener("click", (event) => {
            event.stopPropagation();
            const isOpen = accountToggle.getAttribute("aria-expanded") === "true";
            setDropdownOpen(!isOpen);
        });

        document.addEventListener("click", (event) => {
            if (!accountMenu.contains(event.target)) {
                setDropdownOpen(false);
            }
        });

        document.addEventListener("keydown", (event) => {
            if (event.key === "Escape" && !accountDropdown.hidden) {
                setDropdownOpen(false);
                accountToggle.focus();
            }
        });
    }

    // Live Kathmandu (NPT) clock on editorial landing hero
    const nepalClock = document.getElementById("nepal-live-time");
    if (nepalClock) {
        const updateNepalTime = () => {
            try {
                const formatted = new Intl.DateTimeFormat("en-GB", {
                    timeZone: "Asia/Kathmandu",
                    hour: "2-digit",
                    minute: "2-digit",
                    second: "2-digit",
                    hour12: false,
                }).format(new Date());
                nepalClock.textContent = `${formatted} NPT`;
            } catch {
                nepalClock.textContent = "NPT (UTC+5:45)";
            }
        };
        updateNepalTime();
        setInterval(updateNepalTime, 1000);
    }

    // Home navigation dropdown (hover with close delay + click + keyboard support)
    const homeDropdown = document.getElementById("home-dropdown");
    const homeToggle = document.getElementById("home-dropdown-toggle");
    const homeMenu = document.getElementById("home-dropdown-menu");

    if (homeDropdown && homeToggle && homeMenu) {
        let closeTimer = null;

        const setHomeMenuOpen = (isOpen) => {
            if (closeTimer) {
                clearTimeout(closeTimer);
                closeTimer = null;
            }
            homeMenu.hidden = !isOpen;
            homeDropdown.classList.toggle("is-open", isOpen);
            homeToggle.setAttribute("aria-expanded", String(isOpen));
        };

        const scheduleClose = () => {
            if (closeTimer) clearTimeout(closeTimer);
            closeTimer = setTimeout(() => setHomeMenuOpen(false), 180);
        };

        homeDropdown.addEventListener("mouseenter", () => {
            setHomeMenuOpen(true);
        });

        homeDropdown.addEventListener("mouseleave", () => {
            scheduleClose();
        });

        homeToggle.addEventListener("click", (event) => {
            event.stopPropagation();
            const isOpen = homeToggle.getAttribute("aria-expanded") === "true";
            setHomeMenuOpen(!isOpen);
        });

        homeMenu.querySelectorAll("a").forEach((link) => {
            link.addEventListener("click", () => setHomeMenuOpen(false));
        });

        document.addEventListener("click", (event) => {
            if (!homeDropdown.contains(event.target)) {
                setHomeMenuOpen(false);
            }
        });

        document.addEventListener("keydown", (event) => {
            if (event.key === "Escape" && !homeMenu.hidden) {
                setHomeMenuOpen(false);
                homeToggle.focus();
            }
        });
    }

    // In-Web Notification Center (dropdown + live WebSocket + polling fallback + toasts)
    const notifMenu = document.getElementById("notif-menu");
    const notifToggle = document.getElementById("notif-menu-toggle");
    const notifDropdown = document.getElementById("notif-menu-dropdown");
    const notifBadge = document.getElementById("notif-badge");
    const notifDropdownCount = document.getElementById("notif-dropdown-count");
    const notifListEl = document.getElementById("notif-dropdown-list");
    const notifMarkAllBtn = document.getElementById("notif-mark-all-btn");
    const toastStack = document.getElementById("live-notif-toast-stack");

    if (notifMenu && notifToggle && notifDropdown) {
        const feedUrl = notifMenu.dataset.feedUrl;
        const markAllUrl = notifMenu.dataset.markAllUrl;
        const listUrl = notifMenu.dataset.listUrl || "/accounts/notifications/";

        const getCookie = (name) => {
            const cookies = document.cookie ? document.cookie.split(";") : [];
            for (const c of cookies) {
                const trimmed = c.trim();
                if (trimmed.startsWith(`${name}=`)) {
                    return decodeURIComponent(trimmed.slice(name.length + 1));
                }
            }
            return "";
        };

        const getCsrfToken = () => {
            const input = document.querySelector('input[name="csrfmiddlewaretoken"]');
            if (input && input.value) return input.value;
            return getCookie("csrftoken");
        };

        const seenIds = new Set();
        try {
            const savedSeen = JSON.parse(sessionStorage.getItem("gharjagga_seen_notifs") || "[]");
            if (Array.isArray(savedSeen)) {
                savedSeen.forEach((id) => seenIds.add(id));
            }
        } catch {
            // ignore storage errors
        }

        const persistSeenIds = () => {
            try {
                const tail = Array.from(seenIds).slice(-40);
                sessionStorage.setItem("gharjagga_seen_notifs", JSON.stringify(tail));
            } catch {
                // ignore storage errors
            }
        };
        persistSeenIds();

        const setNotifDropdownOpen = (isOpen) => {
            notifDropdown.hidden = !isOpen;
            notifToggle.setAttribute("aria-expanded", String(isOpen));
        };

        const updateBadgeCount = (unreadCount) => {
            const count = Math.max(0, Number(unreadCount) || 0);
            if (notifBadge) {
                if (count > 0) {
                    notifBadge.textContent = count > 99 ? "99+" : String(count);
                    notifBadge.hidden = false;
                } else {
                    notifBadge.textContent = "";
                    notifBadge.hidden = true;
                }
            }
            if (notifDropdownCount) {
                notifDropdownCount.textContent = `${count} unread`;
            }
            if (notifMarkAllBtn) {
                notifMarkAllBtn.hidden = count === 0;
            }
        };

        const buildMarkUrl = (id) => `/accounts/notifications/${encodeURIComponent(id)}/read/`;
        const buildDeleteUrl = (id) => `/accounts/notifications/${encodeURIComponent(id)}/delete/`;

        const getCategorySymbol = (category) => {
            const icons = {
                verification: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"></path><polyline points="9 12 11 14 15 10"></polyline></svg>`,
                inquiry: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"></path><polyline points="9 22 9 12 15 12 15 22"></polyline></svg>`,
                message: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path></svg>`,
                report: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path><line x1="12" y1="9" x2="12" y2="13"></line><line x1="12" y1="17" x2="12.01" y2="17"></line></svg>`,
                account: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"></path><circle cx="12" cy="7" r="4"></circle></svg>`,
            };
            return icons[category] || `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"></path><path d="M13.73 21a2 2 0 0 1-3.46 0"></path></svg>`;
        };

        const closeAllRowMenus = (exceptMenu = null) => {
            if (!notifListEl) return;
            notifListEl.querySelectorAll(".notif-row-menu").forEach((menu) => {
                if (menu !== exceptMenu) menu.hidden = true;
            });
        };

        const postNotifAction = async (url, params = {}) => {
            const res = await fetch(url, {
                method: "POST",
                keepalive: true,
                credentials: "same-origin",
                headers: {
                    "X-CSRFToken": getCsrfToken(),
                    "X-Requested-With": "XMLHttpRequest",
                },
                body: new URLSearchParams(params),
            });
            return res.ok ? res.json() : null;
        };

        const renderNotificationsList = (items) => {
            if (!notifListEl) return;
            notifListEl.innerHTML = "";
            if (!items || items.length === 0) {
                const emptyDiv = document.createElement("div");
                emptyDiv.className = "notif-dropdown-empty";
                const p = document.createElement("p");
                p.textContent = "You are all caught up. No notifications yet.";
                emptyDiv.appendChild(p);
                notifListEl.appendChild(emptyDiv);
                return;
            }

            items.forEach((item) => {
                const row = document.createElement("div");
                row.className = `notif-row is-${item.level || "info"}${item.is_read ? "" : " is-unread"}`;
                row.dataset.notifId = item.id;

                const mainLink = document.createElement("a");
                mainLink.href = item.target_url || listUrl;
                mainLink.className = "notif-row-main";

                const avatar = document.createElement("div");
                avatar.className = `notif-avatar is-${item.category || "system"} is-level-${item.level || "info"}`;
                avatar.innerHTML = getCategorySymbol(item.category);

                const unreadDot = document.createElement("span");
                unreadDot.className = "notif-avatar-dot";
                unreadDot.setAttribute("aria-hidden", "true");
                if (item.is_read) unreadDot.hidden = true;
                avatar.appendChild(unreadDot);

                const textCol = document.createElement("div");
                textCol.className = "notif-row-body";

                const headline = document.createElement("p");
                headline.className = "notif-row-headline";
                const titleStrong = document.createElement("strong");
                titleStrong.textContent = item.title || "Notification";
                headline.appendChild(titleStrong);

                const metaLine = document.createElement("span");
                metaLine.className = "notif-row-meta";
                metaLine.textContent = `${item.category_label || "Update"} • ${item.time_ago || "Just now"}`;

                textCol.appendChild(headline);
                textCol.appendChild(metaLine);
                mainLink.appendChild(avatar);
                mainLink.appendChild(textCol);

                mainLink.addEventListener("click", async (ev) => {
                    if (row.classList.contains("is-unread")) {
                        ev.preventDefault();
                        row.classList.remove("is-unread");
                        unreadDot.hidden = true;
                        const currentCount = Number(notifBadge ? notifBadge.textContent : "0") || 0;
                        if (currentCount > 0) {
                            updateBadgeCount(currentCount - 1);
                        }
                        try {
                            const data = await postNotifAction(buildMarkUrl(item.id), { action: "read" });
                            if (data && typeof data.unread_count === "number") {
                                updateBadgeCount(data.unread_count);
                            }
                        } catch {
                            // navigate anyway
                        }
                        window.location.href = mainLink.href;
                    }
                });

                const moreWrap = document.createElement("div");
                moreWrap.className = "notif-row-actions";

                const kebabBtn = document.createElement("button");
                kebabBtn.type = "button";
                kebabBtn.className = "notif-kebab-btn";
                kebabBtn.setAttribute("aria-label", "Notification actions");
                kebabBtn.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="12" cy="5" r="2"></circle><circle cx="12" cy="12" r="2"></circle><circle cx="12" cy="19" r="2"></circle></svg>`;

                const rowMenu = document.createElement("div");
                rowMenu.className = "notif-row-menu";
                rowMenu.hidden = true;

                const toggleReadBtn = document.createElement("button");
                toggleReadBtn.type = "button";
                toggleReadBtn.textContent = item.is_read ? "Mark as unread" : "Mark as read";
                toggleReadBtn.addEventListener("click", async (ev) => {
                    ev.preventDefault();
                    ev.stopPropagation();
                    const nextAction = row.classList.contains("is-unread") ? "read" : "unread";
                    const data = await postNotifAction(buildMarkUrl(item.id), { action: nextAction });
                    if (data && data.ok) {
                        const unreadNow = !data.is_read;
                        row.classList.toggle("is-unread", unreadNow);
                        unreadDot.hidden = !unreadNow;
                        toggleReadBtn.textContent = unreadNow ? "Mark as read" : "Mark as unread";
                        updateBadgeCount(data.unread_count);
                    }
                    rowMenu.hidden = true;
                });

                const removeBtn = document.createElement("button");
                removeBtn.type = "button";
                removeBtn.className = "is-danger";
                removeBtn.textContent = "Remove";
                removeBtn.addEventListener("click", async (ev) => {
                    ev.preventDefault();
                    ev.stopPropagation();
                    const data = await postNotifAction(buildDeleteUrl(item.id));
                    if (data && data.ok) {
                        updateBadgeCount(data.unread_count);
                        row.remove();
                        if (!notifListEl.querySelector(".notif-row")) {
                            renderNotificationsList([]);
                        }
                    }
                });

                rowMenu.appendChild(toggleReadBtn);
                rowMenu.appendChild(removeBtn);

                kebabBtn.addEventListener("click", (ev) => {
                    ev.preventDefault();
                    ev.stopPropagation();
                    const wasHidden = rowMenu.hidden;
                    closeAllRowMenus(rowMenu);
                    rowMenu.hidden = !wasHidden;
                });

                moreWrap.appendChild(kebabBtn);
                moreWrap.appendChild(rowMenu);

                row.appendChild(mainLink);
                row.appendChild(moreWrap);
                notifListEl.appendChild(row);
            });
        };

        const showLiveToast = (item) => {
            if (!toastStack || !item) return;
            const toast = document.createElement("div");
            toast.className = `live-notif-toast is-${item.level || "info"}`;
            toast.setAttribute("role", "status");

            const body = document.createElement("a");
            body.href = item.target_url || listUrl;
            body.className = "live-notif-toast-link";

            const kicker = document.createElement("span");
            kicker.className = "live-notif-toast-cat";
            kicker.textContent = item.category_label || "Notification";

            const title = document.createElement("strong");
            title.textContent = item.title || "New notification";

            const msg = document.createElement("p");
            msg.textContent = "Click to view notification details";

            body.appendChild(kicker);
            body.appendChild(title);
            body.appendChild(msg);
            body.addEventListener("click", async (ev) => {
                if (!item.is_read) {
                    ev.preventDefault();
                    try {
                        await postNotifAction(buildMarkUrl(item.id), { action: "read" });
                    } catch {
                        // proceed
                    }
                    window.location.href = body.href;
                }
            });

            const closeBtn = document.createElement("button");
            closeBtn.type = "button";
            closeBtn.className = "live-notif-toast-close";
            closeBtn.setAttribute("aria-label", "Dismiss notification");
            closeBtn.innerHTML = "&times;";
            closeBtn.addEventListener("click", () => toast.remove());

            toast.appendChild(body);
            toast.appendChild(closeBtn);
            toastStack.appendChild(toast);

            setTimeout(() => {
                toast.classList.add("is-fading");
                setTimeout(() => toast.remove(), 350);
            }, 6500);
        };

        let hasBootstrapped = false;
        const refreshNotifications = async (allowToasts = true) => {
            if (!feedUrl || (document.hidden && hasBootstrapped)) return;
            try {
                const res = await fetch(feedUrl, {
                    headers: { "X-Requested-With": "XMLHttpRequest" },
                });
                if (!res.ok) return;
                const data = await res.json();
                updateBadgeCount(data.unread_count);
                renderNotificationsList(data.notifications);

                if (Array.isArray(data.notifications)) {
                    let added = false;
                    data.notifications.forEach((n) => {
                        if (n.id && !seenIds.has(n.id)) {
                            seenIds.add(n.id);
                            added = true;
                            if (allowToasts && hasBootstrapped && !n.is_read) {
                                showLiveToast(n);
                            }
                        }
                    });
                    if (added) persistSeenIds();
                }
                hasBootstrapped = true;
            } catch {
                // silent failure on network hiccup
            }
        };

        notifToggle.addEventListener("click", (event) => {
            event.stopPropagation();
            if (accountDropdown && !accountDropdown.hidden) {
                accountDropdown.hidden = true;
                accountToggle.setAttribute("aria-expanded", "false");
            }
            const isOpen = notifToggle.getAttribute("aria-expanded") === "true";
            setNotifDropdownOpen(!isOpen);
            if (!isOpen) {
                refreshNotifications();
            }
        });

        if (notifMarkAllBtn && markAllUrl) {
            notifMarkAllBtn.addEventListener("click", async (event) => {
                event.preventDefault();
                event.stopPropagation();
                try {
                    const data = await postNotifAction(markAllUrl);
                    if (data && data.ok) {
                        updateBadgeCount(0);
                        if (notifListEl) {
                            notifListEl.querySelectorAll(".notif-row").forEach((el) => {
                                el.classList.remove("is-unread");
                                const dot = el.querySelector(".notif-avatar-dot");
                                if (dot) dot.hidden = true;
                                const toggleBtn = el.querySelector(".notif-row-menu button");
                                if (toggleBtn) toggleBtn.textContent = "Mark as unread";
                            });
                        }
                    }
                } catch {
                    // ignore
                }
            });
        }

        window.addEventListener("pageshow", () => {
            refreshNotifications(false);
        });

        document.addEventListener("click", (event) => {
            if (!event.target.closest(".notif-row-actions")) {
                closeAllRowMenus();
            }
            if (!notifMenu.contains(event.target)) {
                setNotifDropdownOpen(false);
            }
        });

        document.addEventListener("keydown", (event) => {
            if (event.key === "Escape" && !notifDropdown.hidden) {
                setNotifDropdownOpen(false);
                notifToggle.focus();
            }
        });

        // Connect live WebSocket notifications when ASGI/Channels is active, with polling fallback
        let notifSocket = null;
        const connectNotifSocket = () => {
            if (!("WebSocket" in window)) return;
            const scheme = window.location.protocol === "https:" ? "wss" : "ws";
            try {
                notifSocket = new WebSocket(`${scheme}://${window.location.host}/ws/notifications/`);
                notifSocket.onmessage = (event) => {
                    try {
                        const payload = JSON.parse(event.data);
                        if (payload.type === "notification" && payload.notification) {
                            const n = payload.notification;
                            if (n.id && !seenIds.has(n.id)) {
                                seenIds.add(n.id);
                                persistSeenIds();
                                showLiveToast(n);
                            }
                            refreshNotifications();
                        }
                    } catch {
                        // ignore parse errors
                    }
                };
            } catch {
                // fallback polling handles updates under WSGI
            }
        };
        refreshNotifications(false);
        connectNotifSocket();
        setInterval(() => refreshNotifications(true), 15000);
    }
});
