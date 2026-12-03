(() => {
    "use strict";

    function initializeAgentBroadcast() {
        const terminal = document.getElementById("agentBroadcastTerminal");
        if (!terminal || terminal.dataset.initialized === "true") return;

        terminal.dataset.initialized = "true";

        const messages = terminal.querySelector("#broadcastMessages");
        const footer = terminal.querySelector("#broadcastFooter");
        const pauseButton = terminal.querySelector("#broadcastPauseButton");
        const soundButton = terminal.querySelector("#broadcastSoundButton");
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
        let soundEnabled = false;
        let audioContext = null;

        function playNotificationSound() {
            if (!soundEnabled || !audioContext) return;

            if (audioContext.state === "suspended") {
                audioContext.resume().catch(() => {});
            }

            const oscillator = audioContext.createOscillator();
            const gain = audioContext.createGain();
            const now = audioContext.currentTime;

            oscillator.type = "sine";
            oscillator.frequency.setValueAtTime(880, now);

            gain.gain.setValueAtTime(0.0001, now);
            gain.gain.exponentialRampToValueAtTime(0.035, now + 0.015);
            gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.14);

            oscillator.connect(gain);
            gain.connect(audioContext.destination);

            oscillator.start(now);
            oscillator.stop(now + 0.15);
        }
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

            const senderIndex = Math.floor(Math.random() * agents.length);
            const sender = agents[senderIndex];

            const recipients = agents.filter(
                (_, index) => index !== senderIndex
            );

            const recipient = recipients.length
                ? recipients[Math.floor(Math.random() * recipients.length)]
                : null;

            const target = recipient ? recipient.name : "FLEET CONTROL";

            const conversations = [
                `Hey ${target}, how is your assignment going?`,
                `Just completed my checkpoint. Moving to the next location.`,
                `Traffic is moving normally in my area.`,
                `GPS signal is stable. Position monitoring is active.`,
                `Battery status looks good. Continuing the assignment.`,
                `Copy that. I am proceeding to the next checkpoint.`,
                `I have completed my current route segment.`,
                `Can you confirm that your connection is stable?`,
                `Connection is stable here. All systems operational.`,
                `I am checking the next assigned service area.`,
                `Route looks clear. No delays to report.`,
                `Acknowledged. I will keep monitoring my position.`,
                `My latest simulated status is normal.`,
                `Everything is running smoothly on my side.`,
                `I am approaching the next checkpoint.`,
                `Understood. Please keep the team updated.`,
                `Checkpoint reached. Ready for the next assignment.`,
                `I am available for another assignment.`,
                `Signal check completed. No simulated issues detected.`,
                `Thanks for the update. Continuing as planned.`
            ];

            const message = conversations[
                Math.floor(Math.random() * conversations.length)
            ];

            count++;

            history.push({
                name: recipient
                    ? `${sender.name} → ${recipient.name}`
                    : sender.name,
                code: sender.code,
                message: `[SIMULATED CHAT] ${message}`,
                url: null,
                time: new Date().toLocaleTimeString()
            });

            playNotificationSound();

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

        soundButton.addEventListener("click", () => {
            const AudioContextClass =
                window.AudioContext || window.webkitAudioContext;

            if (!AudioContextClass) {
                soundButton.textContent = "Sound unavailable";
                soundButton.disabled = true;
                return;
            }

            if (!soundEnabled) {
                try {
                    if (!audioContext) {
                        audioContext = new AudioContextClass();
                    }

                    audioContext.resume().catch(() => {});
                    soundEnabled = true;
                } catch (error) {
                    soundEnabled = false;
                    soundButton.textContent = "Sound OFF";
                    return;
                }
            } else {
                soundEnabled = false;
            }

            soundButton.textContent = soundEnabled ? "Sound ON" : "Sound OFF";
            soundButton.setAttribute(
                "aria-label",
                soundEnabled
                    ? "Turn notification sound off"
                    : "Turn notification sound on"
            );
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