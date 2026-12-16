document.addEventListener("DOMContentLoaded", () => {
    // 1. Live sidebar thread filtering
    const searchInput = document.getElementById("chat-search-input");
    const threadItems = document.querySelectorAll("#chat-thread-list .chat-thread-item");
    if (searchInput && threadItems.length > 0) {
        searchInput.addEventListener("input", () => {
            const term = searchInput.value.trim().toLowerCase();
            threadItems.forEach((item) => {
                const hay = (item.dataset.search || "").toLowerCase();
                item.hidden = Boolean(term && !hay.includes(term));
            });
        });
    }

    // 2. Top Tabs Switching (Chat | Media | Links | Pinned)
    const tabBtns = document.querySelectorAll(".chat-tab-btn");
    const tabPanels = {
        chat: document.getElementById("tab-panel-chat"),
        media: document.getElementById("tab-panel-media"),
        links: document.getElementById("tab-panel-links"),
        pinned: document.getElementById("tab-panel-pinned"),
    };

    const activateTab = (tabName) => {
        tabBtns.forEach((btn) => {
            const isTarget = btn.dataset.tab === tabName;
            btn.classList.toggle("is-active", isTarget);
            btn.setAttribute("aria-selected", isTarget ? "true" : "false");
        });
        Object.entries(tabPanels).forEach(([key, panel]) => {
            if (panel) panel.hidden = key !== tabName;
        });
    };

    tabBtns.forEach((btn) => {
        btn.addEventListener("click", () => activateTab(btn.dataset.tab));
    });

    const logEl = document.getElementById("chat-messages-log");
    const formEl = document.getElementById("chat-message-form");
    const inputEl = document.getElementById("id_message");
    const fileInput = document.getElementById("id_attachment");
    const previewEl = document.getElementById("chat-attachment-preview");
    const previewNameEl = document.getElementById("chat-attachment-filename");
    const previewClearBtn = document.getElementById("chat-attachment-clear");
    const statusEl = document.getElementById("chat-ws-status");
    const errorEl = document.getElementById("chat-error-banner");

    const mediaGridEl = document.getElementById("chat-media-grid");
    const linksListEl = document.getElementById("chat-links-list");
    const pinnedListEl = document.getElementById("chat-pinned-list");
    const countMediaEl = document.getElementById("tab-count-media");
    const countLinksEl = document.getElementById("tab-count-links");
    const countPinnedEl = document.getElementById("tab-count-pinned");

    if (!logEl || !formEl || !inputEl) return;

    const roomId = logEl.dataset.roomId;
    const currentUserId = Number(logEl.dataset.userId || 0);
    const fallbackPeerInitials = logEl.dataset.peerInitials || "U";
    const csrfToken = formEl.querySelector('input[name="csrfmiddlewaretoken"]')?.value || "";
    const MAX_LEN = 2000;

    let socket = null;
    let reconnectTimer = null;
    let reconnectAttempts = 0;

    const scrollToBottom = () => {
        logEl.scrollTop = logEl.scrollHeight;
    };

    const showError = (msg) => {
        if (!errorEl) return;
        errorEl.textContent = msg;
        errorEl.hidden = false;
    };

    const clearError = () => {
        if (!errorEl) return;
        errorEl.textContent = "";
        errorEl.hidden = true;
    };

    const setStatus = (label, stateClass) => {
        if (!statusEl) return;
        statusEl.textContent = label;
        statusEl.className = `chat-status-pill ${stateClass}`;
    };

    const clearAttachmentSelection = () => {
        if (fileInput) fileInput.value = "";
        if (previewNameEl) previewNameEl.textContent = "";
        if (previewEl) previewEl.hidden = true;
    };

    if (fileInput && previewEl && previewNameEl) {
        fileInput.addEventListener("change", () => {
            const file = fileInput.files && fileInput.files[0];
            if (!file) {
                clearAttachmentSelection();
                return;
            }
            previewNameEl.textContent = `${file.name} (${Math.max(1, Math.round(file.size / 1024))} KB)`;
            previewEl.hidden = false;
        });
    }

    if (previewClearBtn) {
        previewClearBtn.addEventListener("click", clearAttachmentSelection);
    }

    const renderTextWithLinks = (container, text) => {
        const regex = /(https?:\/\/[^\s<>"']+)/gi;
        const parts = String(text || "").split(regex);
        parts.forEach((part) => {
            if (!part) return;
            if (/^https?:\/\//i.test(part)) {
                const a = document.createElement("a");
                a.href = part;
                a.target = "_blank";
                a.rel = "noopener noreferrer";
                a.textContent = part;
                container.appendChild(a);
            } else {
                container.appendChild(document.createTextNode(part));
            }
        });
    };

    const incrementBadge = (el, delta) => {
        if (!el) return;
        const current = parseInt(el.textContent || "0", 10) || 0;
        el.textContent = String(Math.max(0, current + delta));
    };

    const appendToMediaTab = (data) => {
        if (!mediaGridEl || !data.attachment_url) return;
        if (mediaGridEl.querySelector(`[data-message-id="${data.message_id}"]`)) return;
        document.getElementById("media-empty-msg")?.remove();

        const tile = document.createElement("div");
        tile.className = "chat-media-tile";
        tile.dataset.messageId = String(data.message_id);

        if (data.attachment_kind === "image") {
            const link = document.createElement("a");
            link.href = data.attachment_url;
            link.target = "_blank";
            link.rel = "noopener noreferrer";
            const img = document.createElement("img");
            img.src = data.attachment_url;
            img.alt = data.attachment_name || "Attachment";
            link.appendChild(img);
            tile.appendChild(link);
        } else if (data.attachment_kind === "video") {
            const vid = document.createElement("video");
            vid.controls = true;
            vid.preload = "metadata";
            const src = document.createElement("source");
            src.src = data.attachment_url;
            vid.appendChild(src);
            tile.appendChild(vid);
        } else {
            const docLink = document.createElement("a");
            docLink.href = data.attachment_url;
            docLink.className = "chat-media-doc-card";
            docLink.textContent = data.attachment_name || "Download File";
            tile.appendChild(docLink);
        }

        const meta = document.createElement("div");
        meta.className = "chat-media-tile-meta";
        const strong = document.createElement("strong");
        strong.textContent = data.sender_name || "User";
        const time = document.createElement("time");
        time.textContent = data.timestamp_display || "";
        meta.appendChild(strong);
        meta.appendChild(time);
        tile.appendChild(meta);

        mediaGridEl.appendChild(tile);
        incrementBadge(countMediaEl, 1);
    };

    const appendToLinksTab = (data) => {
        if (!linksListEl || !Array.isArray(data.links) || data.links.length === 0) return;
        document.getElementById("links-empty-msg")?.remove();

        data.links.forEach((url) => {
            const li = document.createElement("li");
            li.className = "chat-link-card";
            const a = document.createElement("a");
            a.href = url;
            a.target = "_blank";
            a.rel = "noopener noreferrer";
            a.textContent = url;

            const meta = document.createElement("div");
            meta.className = "chat-link-meta";
            meta.textContent = `Shared by ${data.sender_name || "User"} • ${data.timestamp_display || ""}`;

            li.appendChild(a);
            li.appendChild(meta);
            linksListEl.appendChild(li);
            incrementBadge(countLinksEl, 1);
        });
    };

    const syncPinStateInUI = (messageId, isPinned) => {
        const row = logEl.querySelector(`.chat-bubble-row[data-message-id="${messageId}"]`);
        if (row) {
            row.classList.toggle("is-pinned", isPinned);
            const btn = row.querySelector(".chat-pin-btn");
            if (btn) {
                btn.classList.toggle("is-active", isPinned);
                btn.textContent = isPinned ? "Pinned" : "Pin";
                btn.title = isPinned ? "Unpin message" : "Pin message";
            }
        }

        if (!pinnedListEl) return;
        const existingPinned = pinnedListEl.querySelector(`[data-pinned-id="${messageId}"]`);
        if (isPinned && !existingPinned && row) {
            document.getElementById("pinned-empty-msg")?.remove();
            const li = document.createElement("li");
            li.className = "chat-pinned-card";
            li.dataset.pinnedId = String(messageId);

            const top = document.createElement("div");
            top.className = "chat-pinned-top";
            const sender = document.createElement("strong");
            sender.textContent = row.querySelector(".chat-bubble-author")?.textContent || "You";
            const time = document.createElement("time");
            time.textContent = row.querySelector(".chat-msg-time")?.textContent || "";
            top.appendChild(sender);
            top.appendChild(time);
            li.appendChild(top);

            const text = row.querySelector(".chat-bubble-text")?.textContent;
            if (text) {
                const p = document.createElement("p");
                p.className = "chat-pinned-body";
                p.textContent = text;
                li.appendChild(p);
            }

            const actions = document.createElement("div");
            actions.className = "chat-pinned-actions";
            const form = document.createElement("form");
            form.action = `/messages/pin/${messageId}/`;
            form.method = "post";
            form.className = "inline-form chat-pin-form";
            const btn = document.createElement("button");
            btn.type = "submit";
            btn.className = "btn btn-outline btn-xs";
            btn.textContent = "Unpin";
            form.appendChild(btn);
            actions.appendChild(form);
            li.appendChild(actions);

            pinnedListEl.appendChild(li);
            incrementBadge(countPinnedEl, 1);
        } else if (!isPinned && existingPinned) {
            existingPinned.remove();
            incrementBadge(countPinnedEl, -1);
        }
    };

    const appendMessageBubble = (data) => {
        if (data.message_id && logEl.querySelector(`.chat-bubble-row[data-message-id="${data.message_id}"]`)) {
            return;
        }
        document.getElementById("chat-empty-placeholder")?.remove();

        const isMine =
            typeof data.is_mine === "boolean"
                ? data.is_mine
                : Number(data.sender_id) === currentUserId;

        const row = document.createElement("div");
        row.className = `chat-bubble-row ${isMine ? "is-mine" : "is-theirs"}`;
        if (data.message_id) row.dataset.messageId = String(data.message_id);

        if (!isMine) {
            const avatar = document.createElement("span");
            avatar.className = "chat-msg-avatar";
            avatar.textContent = data.sender_initials || fallbackPeerInitials;
            row.appendChild(avatar);
        }

        const col = document.createElement("div");
        col.className = "chat-bubble-col";

        const bubble = document.createElement("div");
        bubble.className = "chat-bubble";

        if (!isMine) {
            const author = document.createElement("div");
            author.className = "chat-bubble-author";
            author.textContent = data.sender_name || "User";
            bubble.appendChild(author);
        }

        if (data.attachment_url) {
            const attWrap = document.createElement("div");
            attWrap.className = "chat-attachment-block";
            if (data.attachment_kind === "image") {
                const a = document.createElement("a");
                a.href = data.attachment_url;
                a.target = "_blank";
                a.rel = "noopener noreferrer";
                a.className = "chat-media-link";
                const img = document.createElement("img");
                img.src = data.attachment_url;
                img.alt = data.attachment_name || "Attachment";
                img.className = "chat-media-img";
                a.appendChild(img);
                attWrap.appendChild(a);
            } else if (data.attachment_kind === "video") {
                const vid = document.createElement("video");
                vid.controls = true;
                vid.preload = "metadata";
                vid.className = "chat-media-video";
                const src = document.createElement("source");
                src.src = data.attachment_url;
                vid.appendChild(src);
                attWrap.appendChild(vid);
            } else {
                const a = document.createElement("a");
                a.href = data.attachment_url;
                a.className = "chat-file-pill";
                a.textContent = `📎 ${data.attachment_name || "Download Attachment"}`;
                attWrap.appendChild(a);
            }
            bubble.appendChild(attWrap);
        }

        if (data.content) {
            const body = document.createElement("p");
            body.className = "chat-bubble-text";
            renderTextWithLinks(body, data.content);
            bubble.appendChild(body);
        }

        const metaRow = document.createElement("div");
        metaRow.className = "chat-msg-meta-row";

        const time = document.createElement("time");
        time.className = "chat-msg-time";
        if (data.timestamp_iso) time.setAttribute("datetime", data.timestamp_iso);
        time.textContent = data.timestamp_display || "Just now";
        metaRow.appendChild(time);

        if (data.message_id) {
            const pinForm = document.createElement("form");
            pinForm.action = `/messages/pin/${data.message_id}/`;
            pinForm.method = "post";
            pinForm.className = "inline-form chat-pin-form";
            const pinBtn = document.createElement("button");
            pinBtn.type = "submit";
            pinBtn.className = "chat-pin-btn";
            pinBtn.textContent = "Pin";
            pinBtn.title = "Pin message";
            pinForm.appendChild(pinBtn);
            metaRow.appendChild(pinForm);
        }

        col.appendChild(bubble);
        col.appendChild(metaRow);
        row.appendChild(col);

        logEl.appendChild(row);
        scrollToBottom();

        appendToMediaTab(data);
        appendToLinksTab(data);
    };

    // Delegate AJAX Pin / Unpin form submissions cleanly
    document.addEventListener("submit", async (event) => {
        const pinForm = event.target.closest(".chat-pin-form");
        if (!pinForm) return;
        event.preventDefault();

        try {
            const res = await fetch(pinForm.action, {
                method: "POST",
                headers: {
                    "X-Requested-With": "XMLHttpRequest",
                    "X-CSRFToken": csrfToken,
                },
            });
            if (!res.ok) return;
            const data = await res.json();
            if (data.ok) {
                syncPinStateInUI(data.message_id, data.is_pinned);
            }
        } catch {
            // Fall back silently
        }
    });

    const connectWebSocket = () => {
        if (!roomId || typeof WebSocket === "undefined") {
            setStatus("Standard Mode", "is-offline");
            return;
        }

        const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
        const wsUrl = `${protocol}//${window.location.host}/ws/chat/${encodeURIComponent(roomId)}/`;
        socket = new WebSocket(wsUrl);

        socket.addEventListener("open", () => {
            reconnectAttempts = 0;
            clearError();
            setStatus("Live Connected", "is-live");
        });

        socket.addEventListener("message", (event) => {
            let payload;
            try {
                payload = JSON.parse(event.data);
            } catch {
                return;
            }
            if (payload.type === "chat_message") {
                clearError();
                appendMessageBubble(payload);
            } else if (payload.type === "pin_update") {
                syncPinStateInUI(payload.message_id, payload.is_pinned);
            } else if (payload.type === "error") {
                showError(payload.error || "Message could not be sent.");
            }
        });

        socket.addEventListener("close", (event) => {
            if (event.code === 4401 || event.code === 4403) {
                setStatus("Unauthorized", "is-offline");
                showError("Access denied for this private conversation.");
                return;
            }
            setStatus("Reconnecting...", "is-connecting");
            if (reconnectAttempts < 5) {
                reconnectAttempts += 1;
                clearTimeout(reconnectTimer);
                reconnectTimer = setTimeout(connectWebSocket, Math.min(4000, reconnectAttempts * 900));
            } else {
                setStatus("Standard Mode", "is-offline");
            }
        });

        socket.addEventListener("error", () => {
            setStatus("Connection Issue", "is-offline");
        });
    };

    formEl.addEventListener("submit", async (event) => {
        const text = inputEl.value.trim();
        const hasFile = Boolean(fileInput && fileInput.files && fileInput.files.length > 0);

        if (!text && !hasFile) {
            event.preventDefault();
            showError("Please enter a message or attach a media file.");
            return;
        }
        if (text.length > MAX_LEN) {
            event.preventDefault();
            showError(`Message cannot exceed ${MAX_LEN} characters.`);
            return;
        }

        if (hasFile) {
            event.preventDefault();
            clearError();
            const formData = new FormData(formEl);
            try {
                const res = await fetch(formEl.action, {
                    method: "POST",
                    body: formData,
                    headers: { "X-Requested-With": "XMLHttpRequest" },
                });
                const data = await res.json();
                if (!res.ok || !data.ok) {
                    showError(data.error || "Could not upload attachment.");
                    return;
                }
                appendMessageBubble({ ...data.message, is_mine: true });
                inputEl.value = "";
                clearAttachmentSelection();
                inputEl.focus();
            } catch {
                showError("Upload failed. Please check your connection and try again.");
            }
            return;
        }

        if (socket && socket.readyState === WebSocket.OPEN) {
            event.preventDefault();
            clearError();
            socket.send(JSON.stringify({ message: text }));
            inputEl.value = "";
            inputEl.focus();
        }
    });

    inputEl.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            formEl.requestSubmit();
        }
    });

    scrollToBottom();
    connectWebSocket();
});
