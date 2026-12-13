import { escapeHtml, friendlyErrorMessage, requestJson, todayIsoDate } from "../api.js";

function buildWeeklyProse(weekly) {
  if (!weekly) {
    return ["Unable to load this week's summary right now."];
  }

  const totalHours = (weekly.total_minutes_spent / 60).toFixed(1);
  const sentence1 =
    weekly.total_tasks === 0
      ? `Between ${weekly.week_start} and ${weekly.week_end}, no tasks were scheduled or completed yet.`
      : `Between ${weekly.week_start} and ${weekly.week_end}, you finished ${weekly.completed_tasks} of ${weekly.total_tasks} tasks (${weekly.completion_rate_percent}%), putting in ${totalHours} focused hours.`;

  let sentence2 = "No subject study time has been logged this week yet.";
  if (weekly.time_spent_per_subject && weekly.time_spent_per_subject.length > 0) {
    const parts = weekly.time_spent_per_subject.map(
      (b) => `${b.subject} (${b.hours} hr${b.hours === 1 ? "" : "s"})`
    );
    sentence2 = `Your time went to ${parts.join(", ")}.`;
  }

  const sentence3 = `The one habit to fix next week: ${weekly.habit_to_fix} (${weekly.evidence})`;
  return [sentence1, sentence2, sentence3];
}

export async function renderReview(container, { showNotice, clearNotice }) {
  const todayStr = todayIsoDate();
  let weekly = null;
  let evening = null;

  try {
    const [wkRes, evRes] = await Promise.allSettled([
      requestJson(`/scheduler/weekly-review?week_end=${todayStr}`),
      requestJson(`/scheduler/review/today?review_date=${todayStr}`),
    ]);
    if (wkRes.status === "fulfilled") weekly = wkRes.value;
    else showNotice(friendlyErrorMessage(wkRes.reason), "error");

    if (evRes.status === "fulfilled") evening = evRes.value;
  } catch (err) {
    showNotice(friendlyErrorMessage(err), "error");
  }

  const paragraphs = buildWeeklyProse(weekly);

  const eveningHtml = !evening
    ? `<div class="empty-state">
         Today's evening check-in has not run yet.
         <div style="margin-top:0.85rem;">
           <button id="run-evening-btn" class="btn-secondary" type="button">Start evening check-in</button>
         </div>
       </div>`
    : `
      <p>${escapeHtml(evening.prompt_text)}</p>
      ${
        evening.follow_up_question
          ? `<div class="notice is-error" style="margin-bottom:1rem;"><strong>Follow-up:</strong> ${escapeHtml(evening.follow_up_question)}</div>`
          : ""
      }
      ${
        evening.status === "reviewed"
          ? `<p class="small-note">Reviewed. Your note: "${escapeHtml(evening.user_reflection || "")}"</p>`
          : `
            <form id="evening-submit-form" style="display:flex;flex-direction:column;gap:0.85rem;">
              ${
                evening.incomplete_tasks.length > 0
                  ? `
                    <div>
                      <div class="small-note" style="margin-bottom:0.4rem;">Check anything you finished today (unchecked items move to tomorrow):</div>
                      <ul class="checklist">
                        ${evening.incomplete_tasks
                          .map(
                            (t) => `
                            <li class="checklist-item">
                              <label class="checklist-left">
                                <input type="checkbox" class="checklist-checkbox" data-ev-done="${t.task_id}" />
                                <span>${escapeHtml(t.title)} (${escapeHtml(t.course_category)}, ${t.estimated_minutes}m${t.slip_count > 0 ? `, slipped ${t.slip_count}x` : ""})</span>
                              </label>
                            </li>
                          `
                          )
                          .join("")}
                      </ul>
                    </div>
                  `
                  : ""
              }
              <div class="field">
                <label for="ev-reflection">One honest sentence on today</label>
                <textarea id="ev-reflection" rows="2" placeholder="What moved forward, or what got in the way?" required></textarea>
              </div>
              <div>
                <button class="btn-primary" type="submit">Save check-in &amp; move unfinished items</button>
              </div>
            </form>
          `
      }
    `;

  container.innerHTML = `
    <section class="paper-card">
      <div class="section-header">
        <div>
          <h1>Weekly Review</h1>
          <p class="muted" style="margin-bottom:0;">A plain summary of how your week went and one thing to adjust.</p>
        </div>
      </div>

      <div class="prose-block">
        ${paragraphs.map((p) => `<p>${escapeHtml(p)}</p>`).join("")}
      </div>
    </section>

    <section class="paper-card subtle">
      <div class="section-header">
        <h2>Evening check-in</h2>
        ${evening ? `<button id="refresh-evening-btn" class="btn-ghost btn-sm" type="button">Refresh check-in</button>` : ""}
      </div>
      ${eveningHtml}
    </section>
  `;

  const triggerEvening = async () => {
    clearNotice();
    try {
      await requestJson(`/scheduler/run-evening?review_date=${todayStr}`, { method: "POST" });
      await renderReview(container, { showNotice, clearNotice });
    } catch (err) {
      showNotice(friendlyErrorMessage(err), "error");
    }
  };

  container.querySelector("#run-evening-btn")?.addEventListener("click", triggerEvening);
  container.querySelector("#refresh-evening-btn")?.addEventListener("click", triggerEvening);

  container.querySelector("#evening-submit-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearNotice();
    const completedIds = Array.from(container.querySelectorAll("[data-ev-done]:checked")).map((b) =>
      Number(b.getAttribute("data-ev-done"))
    );
    const reflection = container.querySelector("#ev-reflection").value.trim();
    try {
      const updated = await requestJson(`/scheduler/reviews/${todayStr}/submit`, {
        method: "POST",
        body: JSON.stringify({
          reflection,
          completed_task_ids: completedIds,
          auto_move_to_tomorrow: true,
        }),
      });
      await renderReview(container, { showNotice, clearNotice });
      if (updated.follow_up_question) {
        showNotice(updated.follow_up_question, "error");
      } else {
        showNotice("Evening check-in saved.", "done");
      }
    } catch (err) {
      showNotice(friendlyErrorMessage(err), "error");
    }
  });
}
