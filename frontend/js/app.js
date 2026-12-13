import { hydrateIcons } from "./icons.js";
import { renderChat } from "./views/chat.js";
import { renderMarks } from "./views/marks.js";
import { renderPlacement } from "./views/placement.js";
import { renderReview } from "./views/review.js";
import { renderTasks } from "./views/tasks.js";
import { renderToday } from "./views/today.js";

const ROUTES = {
  today: renderToday,
  chat: renderChat,
  tasks: renderTasks,
  marks: renderMarks,
  placement: renderPlacement,
  review: renderReview,
};

const ROUTE_ORDER = ["today", "chat", "tasks", "marks", "placement", "review"];

const mainEl = document.getElementById("app-main");
const noticeEl = document.getElementById("global-notice");
const themeToggleBtn = document.getElementById("theme-toggle");
const themeLabelEl = document.getElementById("theme-label");
const shortcutsToggleBtn = document.getElementById("shortcuts-toggle");
const shortcutsBarEl = document.getElementById("shortcuts-bar");

function showNotice(message, kind = "info") {
  noticeEl.textContent = message;
  noticeEl.className = `notice ${kind === "error" ? "is-error" : kind === "done" ? "is-done" : ""}`;
}

function clearNotice() {
  noticeEl.textContent = "";
  noticeEl.className = "notice hidden";
}

function applyTheme(theme) {
  if (theme === "dark") {
    document.documentElement.setAttribute("data-theme", "dark");
    themeLabelEl.textContent = "Paper";
  } else {
    document.documentElement.removeAttribute("data-theme");
    themeLabelEl.textContent = "Charcoal";
  }
  localStorage.setItem("sensei_theme", theme);
}

function initTheme() {
  const saved = localStorage.getItem("sensei_theme");
  if (saved === "dark" || saved === "light") {
    applyTheme(saved);
    return;
  }
  const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  applyTheme(prefersDark ? "dark" : "light");
}

function getActiveRoute() {
  const hash = window.location.hash.replace(/^#/, "").trim().toLowerCase();
  return ROUTES[hash] ? hash : "today";
}

async function navigate(routeName) {
  const target = ROUTES[routeName] ? routeName : "today";
  if (window.location.hash !== `#${target}`) {
    window.location.hash = target;
  }
  clearNotice();

  for (const tab of document.querySelectorAll(".nav-tab")) {
    const isActive = tab.getAttribute("data-nav") === target;
    tab.classList.toggle("active", isActive);
    tab.setAttribute("aria-current", isActive ? "page" : "false");
  }

  await ROUTES[target](mainEl, { showNotice, clearNotice });
}

for (const el of document.querySelectorAll("[data-nav]")) {
  el.addEventListener("click", (e) => {
    e.preventDefault();
    navigate(el.getAttribute("data-nav"));
  });
}

themeToggleBtn.addEventListener("click", () => {
  const isDark = document.documentElement.getAttribute("data-theme") === "dark";
  applyTheme(isDark ? "light" : "dark");
});

shortcutsToggleBtn.addEventListener("click", () => {
  shortcutsBarEl.classList.toggle("hidden");
});

document.addEventListener("keydown", (e) => {
  const tag = (e.target && e.target.tagName) || "";
  const isTyping = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || e.target?.isContentEditable;
  if (isTyping || e.metaKey || e.ctrlKey || e.altKey) return;

  if (e.key >= "1" && e.key <= "6") {
    e.preventDefault();
    navigate(ROUTE_ORDER[Number(e.key) - 1]);
  } else if (e.key.toLowerCase() === "d") {
    e.preventDefault();
    themeToggleBtn.click();
  } else if (e.key === "?") {
    e.preventDefault();
    shortcutsBarEl.classList.toggle("hidden");
  } else if (e.key === "/") {
    e.preventDefault();
    const targetInput =
      mainEl.querySelector("#chat-input") ||
      mainEl.querySelector("#task-title") ||
      mainEl.querySelector("#quick-title") ||
      mainEl.querySelector("input, textarea");
    targetInput?.focus();
  } else if (e.key.toLowerCase() === "n") {
    const taskInput = mainEl.querySelector("#task-title") || mainEl.querySelector("#quick-title");
    if (taskInput) {
      e.preventDefault();
      taskInput.focus();
    } else {
      e.preventDefault();
      navigate("tasks").then(() => {
        mainEl.querySelector("#task-title")?.focus();
      });
    }
  }
});

window.addEventListener("hashchange", () => {
  navigate(getActiveRoute());
});

hydrateIcons(document);
initTheme();
navigate(getActiveRoute());
