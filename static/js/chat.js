document.addEventListener("DOMContentLoaded", () => {
    // Live sidebar thread filtering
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

    const logEl = document.getElementById("chat-messages-log");
    const formEl = document.getElementById("chat-message-form");
    const inputEl = document.getElementById("id_message");
    const statusEl = document.getElementById("chat-ws-status");
    const errorEl = document.getElementById("chat-error-banner");

    if (!logEl || !formEl || !inputEl) return;

    const roomId = logEl.dataset.roomId;
    const currentUserId = Number(logEl.dataset.userId || 0);
    const fallbackPeerInitials = logEl.dataset.peerInitials || "U";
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

    const appendMessageBubble = (data) => {
        const emptyPlaceholder = document.getElementById("chat-empty-placeholder");
        if (emptyPlaceholder) {
            emptyPlaceholder.remove();
        }

        const isMine =
            typeof data.is_mine === "boolean"
                ? data.is_mine
                : Number(data.sender_id) === currentUserId;

        const row = document.createElement("div");
        row.className = `chat-bubble-row ${isMine ? "is-mine" : "is-theirs"}`;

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

        const body = document.createElement("p");
        body.className = "chat-bubble-text";
        body.textContent = data.content || "";
        bubble.appendChild(body);

        const time = document.createElement("time");
        time.className = "chat-msg-time";
        if (data.timestamp_iso) {
            time.setAttribute("datetime", data.timestamp_iso);
        }
        time.textContent = data.timestamp_display || "Just now";

        col.appendChild(bubble);
        col.appendChild(time);
        row.appendChild(col);

        logEl.appendChild(row);
        scrollToBottom();
    };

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

    formEl.addEventListener("submit", (event) => {
        const text = inputEl.value.trim();
        if (!text) {
            event.preventDefault();
            showError("Please enter a message before sending.");
            return;
        }
        if (text.length > MAX_LEN) {
            event.preventDefault();
            showError(`Message cannot exceed ${MAX_LEN} characters.`);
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
