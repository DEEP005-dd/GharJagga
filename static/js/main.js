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
});
