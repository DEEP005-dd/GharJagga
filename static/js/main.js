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
            if (window.innerWidth > 768 && !mobileDrawer.hidden) {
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
});
