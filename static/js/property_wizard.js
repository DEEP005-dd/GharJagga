document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("property-wizard-form");
    if (!form) return;

    const panes = Array.from(form.querySelectorAll(".wizard-pane"));
    const stepItems = Array.from(document.querySelectorAll(".wizard-step-item"));
    const stepButtons = Array.from(document.querySelectorAll("[data-go-step]"));
    const prevBtn = document.getElementById("wizard-prev-btn");
    const nextBtn = document.getElementById("wizard-next-btn");
    const submitBtn = document.getElementById("wizard-submit-btn");
    const progressText = document.getElementById("wizard-progress-text");
    const progressFill = document.getElementById("wizard-progress-fill");
    const stepAlert = document.getElementById("wizard-step-alert");

    const TOTAL_STEPS = panes.length;
    let currentStep = 1;

    // Leaflet Map State
    let mapInstance = null;
    let markerInstance = null;
    let geocodeController = null;
    const latInput = document.getElementById("id_latitude");
    const lngInput = document.getElementById("id_longitude");
    const pinnedInput = document.getElementById("id_pinned_location");
    const provinceInput = document.getElementById("id_province");
    const districtInput = document.getElementById("id_district");
    const municipalityInput = document.getElementById("id_municipality");
    const searchPlaceBtn = document.getElementById("btn-search-place");
    const locateBtn = document.getElementById("btn-locate-me");

    const populateRegionFields = (address) => {
        if (!address) return;
        const provinceVal = address.state || "";
        const districtVal = address.state_district || address.county || "";
        const municipalityVal =
            address.municipality || address.city || address.town || address.village || "";
        if (provinceInput && provinceVal) provinceInput.value = provinceVal;
        if (districtInput && districtVal) districtInput.value = districtVal;
        if (municipalityInput && municipalityVal) municipalityInput.value = municipalityVal;
    };

    const formatPlaceName = (data) => {
        if (data && data.address) {
            const a = data.address;
            const parts = [
                a.neighbourhood || a.suburb || a.road || a.hamlet || a.village,
                a.town || a.city || a.municipality || a.county,
                a.state_district || a.state,
            ].filter(Boolean);
            const unique = [...new Set(parts)];
            if (unique.length > 0) {
                return unique.join(", ");
            }
        }
        if (data && data.display_name) {
            return data.display_name.split(",").slice(0, 3).join(",").trim();
        }
        return "Pinned location in Nepal";
    };

    const updateMarkerPopup = (placeText) => {
        if (!markerInstance) return;
        const safeText = String(placeText || "Pinned place")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;");
        markerInstance.bindPopup(`<strong>Location:</strong> ${safeText}`).openPopup();
    };

    const resolvePinnedPlace = async (lat, lng) => {
        if (pinnedInput) {
            pinnedInput.value = "Resolving pinned place...";
        }

        if (geocodeController) {
            geocodeController.abort();
        }
        geocodeController = new AbortController();

        try {
            const url = `https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lng)}&zoom=16&addressdetails=1`;
            const response = await fetch(url, {
                signal: geocodeController.signal,
                headers: { "Accept-Language": "en" },
            });
            if (!response.ok) throw new Error("Geocode failed");
            const data = await response.json();
            populateRegionFields(data && data.address);
            const placeName = formatPlaceName(data);
            if (pinnedInput) pinnedInput.value = placeName;
            updateMarkerPopup(placeName);
        } catch (err) {
            if (err && err.name === "AbortError") return;
            const fallbackName = "Pinned location in Nepal";
            if (pinnedInput) pinnedInput.value = fallbackName;
            updateMarkerPopup(fallbackName);
        }
    };

    const searchPlaceOnMap = async () => {
        const query = pinnedInput?.value.trim() || "";
        if (!query) {
            showAlert("Please enter a place name to search on the map.");
            return;
        }
        clearAlert();
        if (searchPlaceBtn) {
            searchPlaceBtn.disabled = true;
            searchPlaceBtn.textContent = "Searching...";
        }

        try {
            const url = `https://nominatim.openstreetmap.org/search?format=jsonv2&q=${encodeURIComponent(query)}&countrycodes=np&addressdetails=1&limit=1`;
            const response = await fetch(url, { headers: { "Accept-Language": "en" } });
            if (!response.ok) throw new Error("Search failed");
            const results = await response.json();
            if (Array.isArray(results) && results.length > 0) {
                const hit = results[0];
                const lat = parseFloat(hit.lat);
                const lon = parseFloat(hit.lon);
                populateRegionFields(hit.address);
                const shortName = formatPlaceName(hit) || query;
                if (pinnedInput) pinnedInput.value = shortName;
                setCoords(lat, lon, true, false);
                updateMarkerPopup(shortName);
            } else {
                showAlert("Place not found in Nepal. Try another nearby locality or click directly on the map.");
            }
        } catch {
            showAlert("Could not reach the map search service. Please click directly on the map to pin.");
        } finally {
            if (searchPlaceBtn) {
                searchPlaceBtn.disabled = false;
                searchPlaceBtn.textContent = "Find on Map";
            }
        }
    };

    const setCoords = (lat, lng, panMap = false, shouldResolve = true) => {
        const fixedLat = Number(lat).toFixed(6);
        const fixedLng = Number(lng).toFixed(6);
        if (latInput) latInput.value = fixedLat;
        if (lngInput) lngInput.value = fixedLng;
        if (markerInstance) {
            markerInstance.setLatLng([lat, lng]);
        }
        if (panMap && mapInstance) {
            mapInstance.flyTo([lat, lng], 14, { duration: 0.65 });
        }
        if (shouldResolve) {
            resolvePinnedPlace(fixedLat, fixedLng);
        }
    };

    const initLeafletMap = () => {
        const mapEl = document.getElementById("property-leaflet-map");
        if (!mapEl || typeof L === "undefined") return;

        if (mapInstance) {
            setTimeout(() => mapInstance.invalidateSize(), 80);
            return;
        }

        const startLat = parseFloat(latInput?.value) || 27.7172;
        const startLng = parseFloat(lngInput?.value) || 85.3240;

        mapInstance = L.map(mapEl).setView([startLat, startLng], 13);

        const osmLayer = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
            maxZoom: 19,
            attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        });

        const esriLayer = L.tileLayer(
            "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
            {
                maxZoom: 19,
                attribution: "Tiles &copy; Esri &mdash; OpenStreetMap contributors",
            }
        );

        let switchedToFallback = false;
        osmLayer.on("tileerror", () => {
            if (switchedToFallback) return;
            switchedToFallback = true;
            if (mapInstance.hasLayer(osmLayer)) {
                mapInstance.removeLayer(osmLayer);
            }
            esriLayer.addTo(mapInstance);
        });

        osmLayer.addTo(mapInstance);
        L.control.layers({ "OpenStreetMap": osmLayer, "Street Map": esriLayer }).addTo(mapInstance);

        markerInstance = L.marker([startLat, startLng], { draggable: true }).addTo(mapInstance);
        updateMarkerPopup(pinnedInput?.value || "Kathmandu, Nepal");

        markerInstance.on("dragend", () => {
            const pos = markerInstance.getLatLng();
            setCoords(pos.lat, pos.lng, false, true);
        });

        mapInstance.on("click", (event) => {
            setCoords(event.latlng.lat, event.latlng.lng, false, true);
        });

        setTimeout(() => mapInstance.invalidateSize(), 100);
    };

    if (searchPlaceBtn) {
        searchPlaceBtn.addEventListener("click", searchPlaceOnMap);
    }

    if (pinnedInput) {
        pinnedInput.addEventListener("keydown", (event) => {
            if (event.key === "Enter") {
                event.preventDefault();
                searchPlaceOnMap();
            }
        });
    }

    if (locateBtn && navigator.geolocation) {
        locateBtn.addEventListener("click", () => {
            locateBtn.disabled = true;
            locateBtn.textContent = "Locating...";
            navigator.geolocation.getCurrentPosition(
                (pos) => {
                    setCoords(pos.coords.latitude, pos.coords.longitude, true);
                    locateBtn.disabled = false;
                    locateBtn.textContent = "Use Current Location";
                },
                () => {
                    locateBtn.disabled = false;
                    locateBtn.textContent = "Use Current Location";
                    showAlert("Could not retrieve your browser location. Please click on the map instead.");
                },
                { timeout: 8000 }
            );
        });
    }

    const saleLandField = document.getElementById("sale-field-land-area");
    const saleBuiltUpField = document.getElementById("sale-field-built-up");
    const rentTypeField = document.getElementById("rent-field-type");
    const rentKitchenField = document.getElementById("rent-field-kitchen");
    const specsSubtitle = document.getElementById("specs-step-subtitle");
    const listingTypeRadios = form.querySelectorAll('input[name="listing_type"]');

    const isRentSelected = () =>
        form.querySelector('input[name="listing_type"]:checked')?.value === "rent";

    const syncListingTypeFields = () => {
        const rentMode = isRentSelected();
        if (saleLandField) saleLandField.hidden = rentMode;
        if (saleBuiltUpField) saleBuiltUpField.hidden = rentMode;
        if (rentTypeField) rentTypeField.hidden = !rentMode;
        if (rentKitchenField) rentKitchenField.hidden = !rentMode;
        if (specsSubtitle) {
            specsSubtitle.textContent = rentMode
                ? "Specify apartment or house, kitchen count, rooms, road access, and property images."
                : "Provide accurate land area, room counts, road access, and property images.";
        }
    };

    listingTypeRadios.forEach((radio) => {
        radio.addEventListener("change", syncListingTypeFields);
    });
    syncListingTypeFields();

    const showAlert = (msg) => {
        if (!stepAlert) return;
        stepAlert.textContent = msg;
        stepAlert.hidden = false;
    };

    const clearAlert = () => {
        if (!stepAlert) return;
        stepAlert.textContent = "";
        stepAlert.hidden = true;
    };

    const validateStep = (step) => {
        clearAlert();
        if (step === 1) {
            const title = document.getElementById("id_title")?.value.trim() || "";
            const price = parseFloat(document.getElementById("id_price")?.value || "0");
            const desc = document.getElementById("id_description")?.value.trim() || "";
            if (title.length < 5) {
                showAlert("Please enter a property title of at least 5 characters.");
                return false;
            }
            if (Number.isNaN(price) || price <= 0) {
                showAlert("Please enter a valid price in NPR greater than 0.");
                return false;
            }
            if (!desc) {
                showAlert("Please enter a short description of your property.");
                return false;
            }
        } else if (step === 2) {
            const pinned = pinnedInput?.value.trim() || "";
            const lat = parseFloat(latInput?.value || "");
            const lng = parseFloat(lngInput?.value || "");
            if (!pinned || pinned === "Resolving pinned place...") {
                showAlert("Please enter or pin a location on the map.");
                return false;
            }
            if (Number.isNaN(lat) || Number.isNaN(lng)) {
                showAlert("Please pin the location on the map.");
                return false;
            }
        } else if (step === 3) {
            if (isRentSelected()) {
                const rentType = document.getElementById("id_rental_property_type")?.value.trim() || "";
                if (!rentType) {
                    showAlert("Please select Apartment or House.");
                    return false;
                }
            } else {
                const area = document.getElementById("id_land_area")?.value.trim() || "";
                if (!area) {
                    showAlert("Please enter the land or property area (e.g. 4 Aana).");
                    return false;
                }
            }
        }
        return true;
    };

    // File previews (up to 7 photos at once with filenames & removal)
    const MAX_PHOTOS = 7;
    const imageInput = document.getElementById("id_images");
    const photoGrid = document.getElementById("photo-preview-grid");
    const photoStatusEl = document.getElementById("photo-upload-status");
    let selectedFiles = [];

    const formatFileSize = (bytes) => {
        if (bytes >= 1024 * 1024) {
            return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
        }
        return `${Math.max(1, Math.round(bytes / 1024))} KB`;
    };

    const syncInputFiles = () => {
        if (!imageInput || typeof DataTransfer === "undefined") return;
        const dt = new DataTransfer();
        selectedFiles.forEach((f) => dt.items.add(f));
        imageInput.files = dt.files;
    };

    const renderPhotoPreviews = () => {
        if (!photoGrid) return;
        photoGrid.innerHTML = "";

        if (photoStatusEl) {
            photoStatusEl.textContent =
                selectedFiles.length > 0
                    ? `${selectedFiles.length} / ${MAX_PHOTOS} photo(s) ready to upload`
                    : `0 / ${MAX_PHOTOS} photos selected`;
        }

        selectedFiles.forEach((file, idx) => {
            const card = document.createElement("div");
            card.className = "photo-preview-item photo-upload-card";

            const thumbWrap = document.createElement("div");
            thumbWrap.className = "photo-thumb-wrap";

            const img = document.createElement("img");
            img.alt = file.name;
            thumbWrap.appendChild(img);

            const reader = new FileReader();
            reader.onload = (e) => {
                img.src = e.target.result;
            };
            reader.readAsDataURL(file);

            const badge = document.createElement("span");
            badge.className = "photo-primary-tag";
            badge.textContent = idx === 0 ? "Cover" : `#${idx + 1}`;
            thumbWrap.appendChild(badge);

            const removeBtn = document.createElement("button");
            removeBtn.type = "button";
            removeBtn.className = "photo-remove-btn";
            removeBtn.setAttribute("aria-label", `Remove ${file.name}`);
            removeBtn.textContent = "×";
            removeBtn.addEventListener("click", () => {
                selectedFiles.splice(idx, 1);
                syncInputFiles();
                renderPhotoPreviews();
            });
            thumbWrap.appendChild(removeBtn);

            const meta = document.createElement("div");
            meta.className = "photo-file-meta";
            const nameEl = document.createElement("span");
            nameEl.className = "photo-file-name";
            nameEl.title = file.name;
            nameEl.textContent = file.name;
            const sizeEl = document.createElement("span");
            sizeEl.className = "photo-file-size";
            sizeEl.textContent = formatFileSize(file.size);
            meta.appendChild(nameEl);
            meta.appendChild(sizeEl);

            card.appendChild(thumbWrap);
            card.appendChild(meta);
            photoGrid.appendChild(card);
        });
    };

    if (imageInput && photoGrid) {
        imageInput.addEventListener("change", () => {
            const incoming = Array.from(imageInput.files || []);
            if (incoming.length === 0) return;

            let skipped = 0;
            incoming.forEach((file) => {
                const duplicate = selectedFiles.some(
                    (f) => f.name === file.name && f.size === file.size && f.lastModified === file.lastModified
                );
                if (duplicate) return;
                if (selectedFiles.length < MAX_PHOTOS) {
                    selectedFiles.push(file);
                } else {
                    skipped += 1;
                }
            });

            if (skipped > 0) {
                showAlert(`You can upload up to ${MAX_PHOTOS} photos at a time. ${skipped} extra file(s) were skipped.`);
            } else {
                clearAlert();
            }

            syncInputFiles();
            renderPhotoPreviews();
        });
    }

    const populateReview = () => {
        const title = document.getElementById("id_title")?.value.trim() || "—";
        const listingChecked = form.querySelector('input[name="listing_type"]:checked');
        const listingLabel = listingChecked ? listingChecked.closest("label")?.textContent.trim() : "For Sale";
        const catSelect = document.getElementById("id_category");
        const catLabel = catSelect ? catSelect.options[catSelect.selectedIndex]?.text : "";
        const priceVal = Number(document.getElementById("id_price")?.value || 0);
        const addrVal = document.getElementById("id_address")?.value.trim() || "";
        const rentMode = isRentSelected();
        const areaVal = document.getElementById("id_land_area")?.value.trim() || "—";
        const rentTypeVal = document.getElementById("id_rental_property_type")?.value.trim() || "—";
        const kitchenVal = document.getElementById("id_kitchens")?.value.trim();
        const beds = document.getElementById("id_bedrooms")?.value || "0";
        const baths = document.getElementById("id_bathrooms")?.value || "0";
        const filesToUpload = selectedFiles.length > 0 ? selectedFiles : Array.from(imageInput?.files || []);
        const photoCount = filesToUpload.length;
        const photoNames = filesToUpload.map((f) => f.name).join(", ");

        document.getElementById("rev-title").textContent = title;
        document.getElementById("rev-type-cat").textContent = `${listingLabel} • ${catLabel}`;
        document.getElementById("rev-price").textContent = priceVal > 0 ? `NPR ${priceVal.toLocaleString()}` : "—";
        document.getElementById("rev-pinned-place").textContent = pinnedInput?.value.trim() || "—";
        document.getElementById("rev-location").textContent = addrVal || "No extra note added";

        const specsLabelEl = document.getElementById("rev-specs-label");
        if (rentMode) {
            if (specsLabelEl) specsLabelEl.textContent = "Property & Rooms";
            const kitchenPart = kitchenVal ? `, ${kitchenVal} Kitchen` : "";
            document.getElementById("rev-specs").textContent = `${rentTypeVal}${kitchenPart} • ${beds} Bed, ${baths} Bath`;
        } else {
            if (specsLabelEl) specsLabelEl.textContent = "Land Area & Rooms";
            document.getElementById("rev-specs").textContent = `${areaVal} • ${beds} Bed, ${baths} Bath`;
        }
        document.getElementById("rev-uploads").textContent =
            photoCount > 0 ? `${photoCount} photo(s): ${photoNames}` : "0 photos";
    };

    const goToStep = (targetStep) => {
        if (targetStep < 1 || targetStep > TOTAL_STEPS) return;
        currentStep = targetStep;
        clearAlert();

        panes.forEach((pane) => {
            const paneStep = Number(pane.dataset.pane);
            const active = paneStep === currentStep;
            pane.hidden = !active;
            pane.classList.toggle("is-active", active);
        });

        stepItems.forEach((item) => {
            const itemStep = Number(item.dataset.step);
            item.classList.toggle("is-active", itemStep === currentStep);
            item.classList.toggle("is-done", itemStep < currentStep);
        });

        if (prevBtn) {
            const hidePrev = currentStep === 1;
            prevBtn.hidden = hidePrev;
            prevBtn.style.display = hidePrev ? "none" : "";
        }
        if (nextBtn) {
            const hideNext = currentStep === TOTAL_STEPS;
            nextBtn.hidden = hideNext;
            nextBtn.style.display = hideNext ? "none" : "";
        }
        if (submitBtn) {
            const hideSubmit = currentStep !== TOTAL_STEPS;
            submitBtn.hidden = hideSubmit;
            submitBtn.style.display = hideSubmit ? "none" : "";
        }

        if (progressText) progressText.textContent = `Step ${currentStep} of ${TOTAL_STEPS}`;
        if (progressFill) progressFill.style.width = `${(currentStep / TOTAL_STEPS) * 100}%`;

        if (currentStep === 2) {
            initLeafletMap();
        }
        if (currentStep === TOTAL_STEPS) {
            populateReview();
        }
    };

    if (nextBtn) {
        nextBtn.addEventListener("click", () => {
            if (validateStep(currentStep)) {
                goToStep(currentStep + 1);
            }
        });
    }

    if (prevBtn) {
        prevBtn.addEventListener("click", () => goToStep(currentStep - 1));
    }

    stepButtons.forEach((btn) => {
        btn.addEventListener("click", () => {
            const target = Number(btn.dataset.goStep);
            if (target <= currentStep || validateStep(currentStep)) {
                goToStep(target);
            }
        });
    });

    // If server-side POST returned errors, jump to the first pane with a field error
    const firstServerError = form.querySelector(".field-error");
    if (firstServerError) {
        const errorPane = firstServerError.closest(".wizard-pane");
        if (errorPane) {
            goToStep(Number(errorPane.dataset.pane));
            return;
        }
    }

    goToStep(1);
});
