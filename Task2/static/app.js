(() => {
  const chatFeed = document.getElementById("chat-feed");
  const chatForm = document.getElementById("chat-form");
  const messageInput = document.getElementById("message-input");
  const modeSelect = document.getElementById("mode-select");
  const servingsInput = document.getElementById("servings-input");
  const dietaryInput = document.getElementById("dietary-input");
  const sendBtn = document.getElementById("send-btn");
  const clearBtn = document.getElementById("clear-btn");
  const formError = document.getElementById("form-error");
  const sessionLabel = document.getElementById("session-label");
  const lastRequestJson = document.getElementById("last-request-json");
  const lastResponseJson = document.getElementById("last-response-json");

  let sessionId = createSessionId();
  sessionLabel.textContent = `Session: ${sessionId}`;

  function createSessionId() {
    return `cook_${Math.random().toString(36).slice(2, 10)}`;
  }

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = String(text ?? "");
    return div.innerHTML;
  }

  function clearEmptyState() {
    const empty = chatFeed.querySelector(".empty-state");
    if (empty) empty.remove();
  }

  function appendUserMessage(text) {
    clearEmptyState();
    const card = document.createElement("div");
    card.className = "msg msg-user";
    card.innerHTML = `<div>${escapeHtml(text)}</div>`;
    chatFeed.appendChild(card);
    chatFeed.scrollTop = chatFeed.scrollHeight;
  }

  function appendErrorCard(errorObj) {
    clearEmptyState();
    const details = errorObj?.details
      ? `<ul>${Object.entries(errorObj.details)
          .map(([k, v]) => `<li><strong>${escapeHtml(k)}:</strong> ${escapeHtml(v)}</li>`)
          .join("")}</ul>`
      : "";
    const card = document.createElement("div");
    card.className = "msg msg-error";
    card.innerHTML = `
      <strong>Error (${escapeHtml(errorObj?.code || "request_failed")}):</strong>
      ${escapeHtml(errorObj?.message || "Something went wrong.")}
      ${details}
    `;
    chatFeed.appendChild(card);
    chatFeed.scrollTop = chatFeed.scrollHeight;
  }

  function appendAssistantCard(data) {
    clearEmptyState();
    const card = document.createElement("article");
    card.className = "msg msg-assistant";

    const metaPills = [];
    if (data.prep_time) metaPills.push(`<span class="meta-pill">Prep: ${escapeHtml(data.prep_time)}</span>`);
    if (data.cook_time) metaPills.push(`<span class="meta-pill">Cook: ${escapeHtml(data.cook_time)}</span>`);
    if (data.servings) metaPills.push(`<span class="meta-pill">Servings: ${escapeHtml(data.servings)}</span>`);

    const ingredientsHtml = data.ingredients?.length
      ? `<h4 class="section-title">Ingredients</h4><ul>${data.ingredients
          .map((item) => `<li>${escapeHtml(item)}</li>`)
          .join("")}</ul>`
      : "";

    const stepsHtml = data.steps?.length
      ? `<h4 class="section-title">Steps</h4><ol>${data.steps
          .map((step) => `<li>${escapeHtml(step)}</li>`)
          .join("")}</ol>`
      : "";

    const subsHtml = data.substitutions?.length
      ? `<h4 class="section-title">Substitutions</h4>${data.substitutions
          .map(
            (sub) => `
          <div class="sub-item">
            <strong>${escapeHtml(sub.original)}</strong> &rarr; ${escapeHtml(sub.replacement)}
            ${sub.notes ? `<div class="muted">${escapeHtml(sub.notes)}</div>` : ""}
          </div>`
          )
          .join("")}`
      : "";

    const tipsHtml = data.tips?.length
      ? `<h4 class="section-title">Chef Tips</h4><ul>${data.tips
          .map((tip) => `<li>${escapeHtml(tip)}</li>`)
          .join("")}</ul>`
      : "";

    const followUpHtml = data.follow_up_question
      ? `<button type="button" class="followup-btn" data-followup="${escapeHtml(
          data.follow_up_question
        )}">💬 ${escapeHtml(data.follow_up_question)}</button>`
      : "";

    card.innerHTML = `
      <div class="card-header">
        <h3 class="card-title">${escapeHtml(data.title)}</h3>
        <span class="type-pill">${escapeHtml(data.response_type.replace("_", " "))}</span>
      </div>
      <p>${escapeHtml(data.summary)}</p>
      ${metaPills.length ? `<div class="meta-pills">${metaPills.join("")}</div>` : ""}
      ${ingredientsHtml}
      ${stepsHtml}
      ${subsHtml}
      ${tipsHtml}
      ${followUpHtml}
    `;

    const followUpBtn = card.querySelector(".followup-btn");
    if (followUpBtn) {
      followUpBtn.addEventListener("click", () => {
        messageInput.value = followUpBtn.dataset.followup || "";
        messageInput.focus();
      });
    }

    chatFeed.appendChild(card);
    chatFeed.scrollTop = chatFeed.scrollHeight;
  }

  async function sendRequest(payload) {
    lastRequestJson.textContent = JSON.stringify(payload, null, 2);
    sendBtn.disabled = true;
    sendBtn.textContent = "Thinking...";
    formError.hidden = true;

    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const json = await response.json();
      lastResponseJson.textContent = JSON.stringify(json, null, 2);

      if (!response.ok || json.status !== "success") {
        appendErrorCard(json.error);
        return;
      }

      appendAssistantCard(json.data);
    } catch (err) {
      const networkErr = { code: "network_error", message: "Could not reach Flask server." };
      lastResponseJson.textContent = JSON.stringify({ status: "error", error: networkErr }, null, 2);
      appendErrorCard(networkErr);
    } finally {
      sendBtn.disabled = false;
      sendBtn.textContent = "Send";
    }
  }

  chatForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const message = messageInput.value;
    const dietary = dietaryInput.value
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    const payload = {
      session_id: sessionId,
      message,
      mode: modeSelect.value,
      dietary_preferences: dietary,
    };

    if (servingsInput.value.trim() !== "") {
      payload.servings = Number(servingsInput.value);
    }

    if (message.trim()) {
      appendUserMessage(message.trim());
    }
    messageInput.value = "";
    await sendRequest(payload);
  });

  document.querySelectorAll(".chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      modeSelect.value = chip.dataset.mode || "auto";
      messageInput.value = chip.dataset.prompt || "";
      messageInput.focus();
    });
  });

  clearBtn.addEventListener("click", async () => {
    await fetch(`/api/history/${encodeURIComponent(sessionId)}`, { method: "DELETE" });
    sessionId = createSessionId();
    sessionLabel.textContent = `Session: ${sessionId}`;
    chatFeed.innerHTML = `
      <div class="empty-state">
        <h2>New cooking session started</h2>
        <p>Ask for a recipe, substitution, technique tip, or meal suggestion.</p>
      </div>
    `;
    lastRequestJson.textContent = "{}";
    lastResponseJson.textContent = "{}";
  });
})();
