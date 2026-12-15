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
});
