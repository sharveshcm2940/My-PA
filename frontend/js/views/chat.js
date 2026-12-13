import { escapeHtml, friendlyErrorMessage, requestJson, streamChat } from "../api.js";

function renderEntryHtml(role, content) {
  const isSensei = role === "assistant";
  const studentName = localStorage.getItem("sensei_student_name") || "You";
  const speaker = isSensei ? "Sensei" : studentName;
  const initial = isSensei ? "S" : speaker.slice(0, 1).toUpperCase();

  return `
    <article class="chat-entry ${isSensei ? "is-sensei" : ""}">
      <div class="chat-speaker">
        <span class="monogram" aria-hidden="true">${escapeHtml(initial)}</span>
        <span>${escapeHtml(speaker)}</span>
      </div>
      <div class="chat-body">${escapeHtml(content)}</div>
    </article>
  `;
}

export async function renderChat(container, { showNotice, clearNotice }) {
  const sessionId = "default";
  let history = [];
  try {
    history = await requestJson(`/chat/history/${encodeURIComponent(sessionId)}?limit=30`);
  } catch (err) {
    showNotice(friendlyErrorMessage(err), "error");
  }

  const threadContent =
    history.length === 0
      ? `<div class="empty-state">No conversation yet. Ask Sensei what you should work on next, or ask for a first-principles explanation of a topic.</div>`
      : history.map((m) => renderEntryHtml(m.role, m.content)).join("");

  container.innerHTML = `
    <section class="paper-card">
      <div class="section-header">
        <div>
          <h1>Conversation with Sensei</h1>
          <p class="muted" style="margin-bottom:0;">Mentor, teacher, and task commander grounded in your records.</p>
        </div>
        <button id="save-memory-btn" class="btn-secondary btn-sm" type="button">Save summary to notes</button>
      </div>

      <div id="chat-thread" class="chat-thread">
        ${threadContent}
      </div>

      <form id="chat-form" class="chat-composer">
        <div class="chat-composer-row">
          <div class="field" style="flex:1;">
            <label for="chat-input">Your message</label>
            <textarea id="chat-input" rows="2" placeholder="Ask: What should I do now? Or paste a concept you are stuck on." required></textarea>
          </div>
          <button id="chat-send-btn" class="btn-primary" type="submit">Send</button>
        </div>
        <div id="chat-status" class="small-note" aria-live="polite"></div>
      </form>
    </section>
  `;

  const threadEl = container.querySelector("#chat-thread");
  const statusEl = container.querySelector("#chat-status");
  const inputEl = container.querySelector("#chat-input");
  const sendBtn = container.querySelector("#chat-send-btn");
  threadEl.scrollTop = threadEl.scrollHeight;

  container.querySelector("#save-memory-btn")?.addEventListener("click", async () => {
    clearNotice();
    try {
      await requestJson("/memory/summarize-session", {
        method: "POST",
        body: JSON.stringify({ session_id: sessionId }),
      });
      showNotice("Conversation summary saved to your memory notes.", "done");
    } catch (err) {
      showNotice(friendlyErrorMessage(err), "error");
    }
  });

  container.querySelector("#chat-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearNotice();
    const message = inputEl.value.trim();
    if (!message) return;

    const emptyEl = threadEl.querySelector(".empty-state");
    if (emptyEl) emptyEl.remove();

    threadEl.insertAdjacentHTML("beforeend", renderEntryHtml("user", message));
    threadEl.insertAdjacentHTML("beforeend", renderEntryHtml("assistant", ""));
    const replyBody = threadEl.lastElementChild.querySelector(".chat-body");

    inputEl.value = "";
    sendBtn.disabled = true;
    statusEl.textContent = "Writing reply...";
    threadEl.scrollTop = threadEl.scrollHeight;

    try {
      await streamChat({
        message,
        sessionId,
        onToken: (token) => {
          replyBody.textContent += token;
          threadEl.scrollTop = threadEl.scrollHeight;
        },
        onDone: () => {
          statusEl.textContent = "";
        },
      });
    } catch (err) {
      if (!replyBody.textContent.trim()) {
        threadEl.lastElementChild.remove();
      }
      statusEl.textContent = "";
      showNotice(friendlyErrorMessage(err), "error");
    } finally {
      sendBtn.disabled = false;
      inputEl.focus();
    }
  });
}
