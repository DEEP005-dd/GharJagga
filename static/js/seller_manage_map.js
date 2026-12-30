document.addEventListener("DOMContentLoaded", () => {
    const splitLayout = document.getElementById("manage-split-layout");
    const mapCol = document.getElementById("manage-map-col");
    const btnMap = document.getElementById("btn-view-map");
    const btnGrid = document.getElementById("btn-view-grid");
    const fitBtn = document.getElementById("btn-fit-markers");
    const mapEl = document.getElementById("manage-properties-map");
    const dataEl = document.getElementById("manage-map-data");

    // Delete confirmation
    document.querySelectorAll(".js-confirm-delete").forEach((form) => {
        form.addEventListener("submit", (event) => {
            const title = form.dataset.title || "this property";
            if (!window.confirm(`Are you sure you want to delete "${title}"?`)) {
                event.preventDefault();
            }
        });
    });

    // Leaflet Map with Dark Price Pill Markers
    let map = null;
    const markersById = {};
    let allBounds = null;

    const escapeHtml = (str) =>
        String(str || "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;");

    const buildPopupHtml = (item) => {
        const imgHtml = item.image_url
            ? `<img src="${escapeHtml(item.image_url)}" alt="${escapeHtml(item.title)}" class="map-popup-thumb">`
            : `<div class="map-popup-thumb map-popup-thumb-empty">No Photo</div>`;

        return `
            <div class="map-popup-card">
                ${imgHtml}
                <div class="map-popup-info">
                    <span class="map-popup-status">&bull; ${escapeHtml(item.listing_type)} &middot; ${escapeHtml(item.status)}</span>
                    <div class="map-popup-price">NPR ${escapeHtml(item.price)}</div>
                    <div class="map-popup-specs">${item.bedrooms} bed &bull; ${item.bathrooms} bath &bull; ${escapeHtml(item.land_area)}</div>
                    <div class="map-popup-loc">${escapeHtml(item.location)}</div>
                    <a href="${escapeHtml(item.detail_url)}" class="map-popup-link">View Details &rarr;</a>
                </div>
            </div>
        `;
    };

    const initManageMap = () => {
        if (!mapEl || typeof L === "undefined") return;

        let items = [];
        try {
            items = JSON.parse(dataEl?.textContent || "[]");
        } catch {
            items = [];
        }

        map = L.map(mapEl).setView([27.7172, 85.3240], 7);

        const osmLayer = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
            maxZoom: 19,
            attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        });
        const esriLayer = L.tileLayer(
            "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
            { maxZoom: 19, attribution: "Tiles &copy; Esri" }
        );
        let fellBack = false;
        osmLayer.on("tileerror", () => {
            if (fellBack) return;
            fellBack = true;
            if (map.hasLayer(osmLayer)) map.removeLayer(osmLayer);
            esriLayer.addTo(map);
        });
        osmLayer.addTo(map);
        L.control.layers({ "OpenStreetMap": osmLayer, "Street Map": esriLayer }).addTo(map);

        if (items.length > 0) {
            const bounds = [];
            items.forEach((item) => {
                if (Number.isNaN(item.lat) || Number.isNaN(item.lng)) return;
                const priceIcon = L.divIcon({
                    className: "price-pin-wrapper",
                    html: `<div class="price-pin-anchor"><div class="price-pin-pill ${item.status_key === "sold" ? "is-sold" : ""}">NPR ${escapeHtml(item.price)}</div><div class="price-pin-dot"></div></div>`,
                    iconSize: [0, 0],
                    iconAnchor: [0, 0],
                    popupAnchor: [0, -18],
                });

                const marker = L.marker([item.lat, item.lng], { icon: priceIcon })
                    .addTo(map)
                    .bindPopup(buildPopupHtml(item), { maxWidth: 340, className: "gharjagga-map-popup" });

                marker.on("click", () => {
                    document.querySelectorAll(".manage-card.is-highlighted").forEach((el) => {
                        el.classList.remove("is-highlighted");
                    });
                    const card = document.querySelector(`.manage-card[data-property-id="${item.id}"]`);
                    if (card) card.classList.add("is-highlighted");
                });

                markersById[item.id] = marker;
                bounds.push([item.lat, item.lng]);
            });

            if (bounds.length === 1) {
                map.setView(bounds[0], 14);
                allBounds = L.latLngBounds(bounds);
            } else if (bounds.length > 1) {
                allBounds = L.latLngBounds(bounds);
                map.fitBounds(allBounds, { padding: [45, 45] });
            }
        }
    };

    initManageMap();

    // Card "Show on Map" focus button
    document.querySelectorAll(".js-focus-map").forEach((btn) => {
        btn.addEventListener("click", () => {
            const id = btn.dataset.propertyId;
            if (splitLayout && splitLayout.classList.contains("is-grid-mode")) {
                setViewMode("map");
            }
            const marker = markersById[id];
            if (marker && map) {
                map.flyTo(marker.getLatLng(), 15, { duration: 0.6 });
                setTimeout(() => marker.openPopup(), 350);
            }
        });
    });

    if (fitBtn) {
        fitBtn.addEventListener("click", () => {
            if (!map || !allBounds) return;
            if (allBounds.getNorthEast().equals(allBounds.getSouthWest())) {
                map.setView(allBounds.getCenter(), 14);
            } else {
                map.fitBounds(allBounds, { padding: [45, 45] });
            }
        });
    }

    // Map / Grid View Switcher
    const setViewMode = (mode) => {
        if (!splitLayout || !mapCol || !btnMap || !btnGrid) return;
        const isGrid = mode === "grid";
        splitLayout.classList.toggle("is-grid-mode", isGrid);
        mapCol.hidden = isGrid;
        btnMap.classList.toggle("is-active", !isGrid);
        btnGrid.classList.toggle("is-active", isGrid);
        if (!isGrid && map) {
            setTimeout(() => map.invalidateSize(), 100);
        }
    };

    if (btnMap && btnGrid) {
        btnMap.addEventListener("click", () => setViewMode("map"));
        btnGrid.addEventListener("click", () => setViewMode("grid"));
    }
});
