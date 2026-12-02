(() => {
    "use strict";

    function initializeAgentBroadcast() {
        const terminal = document.getElementById("agentBroadcastTerminal");
        if (!terminal || terminal.dataset.initialized === "true") return;

        terminal.dataset.initialized = "true";

        const messages = terminal.querySelector("#broadcastMessages");
        const footer = terminal.querySelector("#broadcastFooter");
        const pauseButton = terminal.querySelector("#broadcastPauseButton");
        const clearButton = terminal.querySelector("#broadcastClearButton");
        const minimizeButton = terminal.querySelector("#broadcastMinimizeButton");
        const dragHandle = terminal.querySelector("#broadcastDragHandle");

        const snippets = [
            "gps_status = 'signal_acquired'",
            "agent.check_connection()",
            "location_update = True",
            "signal_strength = 98",
            "tracking_mode = 'active'",
            "await gps.send_heartbeat()",
            "coordinates_valid = True",
            "battery_status = 'normal'",
            "connection.retry_count = 0",
            "agent.sync_status()",
            "gps_accuracy = 'high'",
            "telemetry.transmit()",
            "status = 'monitoring'",
            "if gps_signal: tracking = True",
            "agent.health_check()"
        ];

        let agents = [];
        let history = [];
        let timer = null;
        let paused = false;
        let count = 0;
        let authenticated = false;

        function render() {
            messages.replaceChildren();

            if (!history.length) {
                const empty = document.createElement("div");
                empty.className = "broadcast-entry";
                empty.textContent = "Waiting for simulated broadcasts...";
                messages.appendChild(empty);
            }

            history.forEach(item => {
                const entry = document.createElement("div");
                entry.className = "broadcast-entry";

                const meta = document.createElement("div");
                meta.className = "broadcast-meta";

                const identity = document.createElement("span");
                identity.textContent = `${item.name} [${item.code}]`;

                const time = document.createElement("span");
                time.textContent = item.time;

                const code = document.createElement("div");
                code.className = "broadcast-code";
                code.textContent = item.message;

                meta.append(identity, time);
                entry.append(meta, code);

                if (item.url) {
                    const link = document.createElement("a");
                    link.className = "broadcast-link";
                    link.href = item.url;
                    link.target = "_blank";
                    link.rel = "noopener noreferrer";
                    link.textContent = item.url;
                    link.style.display = "block";
                    link.style.color = "#7dd3fc";
                    link.style.wordBreak = "break-all";
                    entry.appendChild(link);
                }

                messages.appendChild(entry);
            });

            messages.scrollTop = messages.scrollHeight;

            footer.textContent =
                `SIMULATION ONLY | ${agents.length} agent(s) | ${count} messages`;
        }

        function broadcast() {
            if (!authenticated || paused || !agents.length) return;

            const agent = agents[Math.floor(Math.random() * agents.length)];
            const snippet = snippets[Math.floor(Math.random() * snippets.length)];

            const showDatabaseNotice = Math.random() < 0.45;
            const databaseSlug = agent.code
                .toLowerCase()
                .replace(/[^a-z0-9-]+/g, "-")
                .replace(/^-|-$/g, "") || "unknown";

            const databaseName = `agent_${databaseSlug}_records`;
            const databaseUrl =
                `https://${databaseSlug}.agent-db.example.invalid/records`;

            count++;

            history.push({
                name: agent.name,
                code: agent.code,
                message: showDatabaseNotice
                    ? `[SUSPICIOUS DATABASE REFERENCE — SIMULATED] ${databaseName}`
                    : snippet,
                url: showDatabaseNotice ? databaseUrl : null,
                time: new Date().toLocaleTimeString()
            });

            if (history.length > 50) history.shift();

            render();
        }

        function schedule() {
            if (!authenticated || paused || timer !== null) return;

            timer = window.setTimeout(() => {
                timer = null;
                broadcast();
                schedule();
            }, 1000 + Math.floor(Math.random() * 2001));
        }

        function start() {
            authenticated = true;
            terminal.style.display = "block";

            broadcast();
            schedule();
        }

        function stop() {
            authenticated = false;

            if (timer !== null) {
                window.clearTimeout(timer);
                timer = null;
            }

            terminal.style.display = "none";
        }

        function setAgents(list) {
            agents = Array.isArray(list)
                ? list.map(agent => ({
                    name: String(agent.name || "Unnamed agent"),
                    code: String(agent.agent_code || "UNKNOWN")
                }))
                : [];

            render();
        }

        pauseButton.addEventListener("click", () => {
            paused = !paused;

            if (paused) {
                if (timer !== null) {
                    window.clearTimeout(timer);
                    timer = null;
                }
                pauseButton.textContent = "Resume";
                footer.textContent = "SIMULATION PAUSED";
            } else {
                pauseButton.textContent = "Pause";
                schedule();
            }
        });

        clearButton.addEventListener("click", () => {
            history = [];
            render();
        });

        minimizeButton.addEventListener("click", () => {
            const minimized = terminal.classList.toggle("is-minimized");
            minimizeButton.textContent = minimized ? "+" : "−";
        });

        let dragging = false;
        let offsetX = 0;
        let offsetY = 0;

        dragHandle.addEventListener("pointerdown", event => {
            if (event.target.closest("button")) return;

            dragging = true;
            const rect = terminal.getBoundingClientRect();

            offsetX = event.clientX - rect.left;
            offsetY = event.clientY - rect.top;

            dragHandle.setPointerCapture(event.pointerId);
        });

        dragHandle.addEventListener("pointermove", event => {
            if (!dragging) return;

            const maxX = window.innerWidth - terminal.offsetWidth;
            const maxY = window.innerHeight - terminal.offsetHeight;

            terminal.style.left =
                `${Math.max(0, Math.min(maxX, event.clientX - offsetX))}px`;

            terminal.style.top =
                `${Math.max(0, Math.min(maxY, event.clientY - offsetY))}px`;

            terminal.style.right = "auto";
            terminal.style.bottom = "auto";
        });

        dragHandle.addEventListener("pointerup", () => dragging = false);
        dragHandle.addEventListener("pointercancel", () => dragging = false);

        window.agentBroadcast = {
            start,
            stop,
            setAgents
        };

        render();

        const dashboard = document.getElementById("dashboardContent");
        if (dashboard && dashboard.style.display !== "none") {
            start();
        }
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initializeAgentBroadcast);
    } else {
        initializeAgentBroadcast();
    }
})();