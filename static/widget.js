/*
  MBBS Path Finder AI counsellor: chat window for the website.

  Add one tag to a page:
    <script src="https://api.mbbspathfinder.com/counsellor/widget.js" defer></script>

  Options (attributes on the tag):
    data-mode="test"   (default) the chat button shows only after you open any page with ?ai=1
                       (it is remembered in this browser; ?ai=0 hides it again). Visitors never see it.
    data-mode="all"    the chat button shows to every visitor.
    data-api="..."     where the counsellor runs; by default the folder this file was loaded from.
    data-contact="..." where "Talk to a counsellor" goes (the website passes its WhatsApp link).
*/
(function () {
  "use strict";
  if (window.__bpCounsellor) return;
  window.__bpCounsellor = true;

  var script = document.currentScript;
  var mode = (script && script.getAttribute("data-mode")) || "test";
  var api = (script && script.getAttribute("data-api")) || (script ? script.src.replace(/\/widget\.js(\?.*)?$/, "") : "");
  var contactUrl = (script && script.getAttribute("data-contact")) || "/";
  // WhatsApp needs the country code: a 10-digit Indian number gets 91 in front.
  contactUrl = contactUrl.replace(/^(https:\/\/wa\.me\/)(\d{10})$/, "$191$2");
  var KEY = "bp-ai-test";

  // ---- Test mode: show only to people who opened the site with ?ai=1 ----
  try {
    var flag = new URLSearchParams(location.search).get("ai");
    if (flag === "1") localStorage.setItem(KEY, "1");
    if (flag === "0") localStorage.removeItem(KEY);
    if (mode !== "all" && localStorage.getItem(KEY) !== "1") return;
  } catch (e) {
    if (mode !== "all") return;
  }

  var css = [
    ".bpc{--bpc-ink:var(--ink,#14203a);--bpc-muted:var(--muted,#4f5b70);--bpc-paper:var(--sheet,#f8fbf9);--bpc-line:var(--line-soft,#cddcd4);--bpc-cover:var(--cover,#16244a);--bpc-cover-ink:var(--cover-ink,#eef2fa);--bpc-foil:var(--foil,#d4b25e);--bpc-action:var(--action,#c23b1e);--bpc-focus:var(--focus,#4a3a8f);font-family:var(--font,system-ui,sans-serif);color:var(--bpc-ink);font-size:15px;line-height:1.5}",
    ".bpc *{box-sizing:border-box}",
    ".bpc-launch{position:fixed;right:16px;bottom:var(--bpc-bottom,16px);z-index:60;display:flex;align-items:center;gap:8px;min-height:48px;padding:0 18px;border:0;border-radius:999px;background:var(--bpc-cover);color:var(--bpc-cover-ink);font:inherit;font-weight:650;box-shadow:0 6px 18px rgba(20,32,58,.22);cursor:pointer}",
    ".bpc-launch:hover{background:var(--cover-2,#22356a)}",
    ".bpc-launch:focus-visible,.bpc button:focus-visible,.bpc textarea:focus-visible,.bpc a:focus-visible{outline:3px solid var(--bpc-focus);outline-offset:2px}",
    ".bpc-dot{width:8px;height:8px;border-radius:50%;background:var(--bpc-foil)}",
    ".bpc-panel{position:fixed;right:16px;bottom:var(--bpc-bottom,16px);z-index:61;width:380px;max-width:calc(100vw - 24px);height:min(600px,calc(100vh - var(--bpc-bottom,16px) - 24px));display:flex;flex-direction:column;background:var(--bpc-paper);border:1px solid var(--line,#a9bfb5);border-radius:8px;box-shadow:0 12px 32px rgba(20,32,58,.24);overflow:hidden}",
    ".bpc-panel[hidden]{display:none}",
    ".bpc-head{display:flex;align-items:center;gap:10px;padding:12px 14px;background:var(--bpc-cover);color:var(--bpc-cover-ink);border-bottom:3px solid var(--bpc-foil)}",
    ".bpc-title{flex:1;font-weight:680;font-size:16px}",
    ".bpc-tag{font-family:var(--mono,ui-monospace,monospace);font-size:10px;letter-spacing:.04em;text-transform:uppercase;padding:2px 6px;border:1px solid var(--bpc-foil);border-radius:4px;color:var(--bpc-foil)}",
    ".bpc-close{width:36px;height:36px;border:0;background:transparent;color:var(--bpc-cover-ink);font-size:22px;line-height:1;cursor:pointer;border-radius:4px}",
    ".bpc-log{flex:1;overflow-y:auto;padding:14px;display:flex;flex-direction:column;gap:10px}",
    ".bpc-msg{max-width:92%;padding:10px 12px;border-radius:8px;white-space:normal;word-wrap:break-word}",
    ".bpc-msg p{margin:0 0 6px}.bpc-msg p:last-child{margin:0}.bpc-msg ul{margin:4px 0 6px;padding-left:18px}",
    ".bpc-msg a{color:var(--violet,#4a3a8f)}",
    ".bpc-table{border-collapse:collapse;margin:6px 0;font-size:13px;width:100%}",
    ".bpc-table th,.bpc-table td{border:1px solid var(--bpc-line);padding:4px 6px;text-align:left}",
    ".bpc-table th{background:var(--paper,#eef3ef);font-weight:650}",
    ".bpc-bot{align-self:flex-start;background:#fff;border:1px solid var(--bpc-line)}",
    ".bpc-user{align-self:flex-end;background:var(--paper-2,#e2ebe5)}",
    ".bpc-note{font-size:12px;color:var(--bpc-muted)}",
    ".bpc-cta{display:inline-block;margin-top:8px;padding:8px 14px;border-radius:4px;background:var(--bpc-action);color:#fff !important;text-decoration:none;font-weight:650}",
    ".bpc-chips{display:flex;flex-wrap:wrap;gap:6px}",
    ".bpc-chip{border:1px solid var(--line,#a9bfb5);background:#fff;color:var(--bpc-ink);border-radius:999px;padding:6px 10px;font:inherit;font-size:13px;cursor:pointer;text-align:left}",
    ".bpc-chip:hover{border-color:var(--bpc-cover)}",
    ".bpc-form{display:flex;gap:8px;padding:10px;border-top:1px solid var(--bpc-line);background:#fff}",
    ".bpc-form textarea{flex:1;resize:none;overflow-y:hidden;min-height:44px;max-height:120px;padding:10px;border:1px solid var(--line,#a9bfb5);border-radius:4px;font:inherit;color:var(--bpc-ink)}",
    ".bpc-send{min-width:64px;border:0;border-radius:4px;background:var(--bpc-cover);color:var(--bpc-cover-ink);font:inherit;font-weight:650;cursor:pointer}",
    ".bpc-send:disabled{opacity:.6;cursor:default}",
    ".bpc-foot{padding:6px 12px 10px;background:#fff;font-size:11px;color:var(--bpc-muted)}",
    ".bpc-typing span{display:inline-block;width:6px;height:6px;margin-right:3px;border-radius:50%;background:var(--bpc-muted);animation:bpc-b 1s infinite}",
    ".bpc-typing span:nth-child(2){animation-delay:.15s}.bpc-typing span:nth-child(3){animation-delay:.3s}",
    "@keyframes bpc-b{0%,80%,100%{opacity:.25}40%{opacity:1}}",
    "@media (prefers-reduced-motion:reduce){.bpc-typing span{animation:none;opacity:.6}}",
    "@media (max-width:480px){.bpc-panel{right:8px;left:8px;width:auto;max-width:none}}",
  ].join("\n");

  var style = document.createElement("style");
  style.textContent = css;
  document.head.appendChild(style);

  var root = document.createElement("div");
  root.className = "bpc";
  root.innerHTML =
    '<button type="button" class="bpc-launch" aria-expanded="false" aria-controls="bpc-panel"><span class="bpc-dot" aria-hidden="true"></span>Ask AI counsellor</button>' +
    '<section class="bpc-panel" id="bpc-panel" role="dialog" aria-label="AI counsellor" hidden>' +
    '<div class="bpc-head"><span class="bpc-title">AI counsellor</span>' +
    (mode !== "all" ? '<span class="bpc-tag">Test</span>' : "") +
    '<button type="button" class="bpc-close" aria-label="Close chat">&times;</button></div>' +
    '<div class="bpc-log" aria-live="polite"></div>' +
    '<form class="bpc-form"><label class="bpc-sr" for="bpc-q" style="position:absolute;left:-9999px">Your question</label>' +
    '<textarea id="bpc-q" rows="1" maxlength="500" placeholder="Ask your question"></textarea>' +
    '<button type="submit" class="bpc-send">Send</button></form>' +
    '<div class="bpc-foot">AI answers can be wrong. Check important facts with a counsellor.</div>' +
    "</section>";
  document.body.appendChild(root);

  var launch = root.querySelector(".bpc-launch");
  var panel = root.querySelector(".bpc-panel");
  var closeBtn = root.querySelector(".bpc-close");
  var log = root.querySelector(".bpc-log");
  var form = root.querySelector(".bpc-form");
  var input = root.querySelector("textarea");
  var send = root.querySelector(".bpc-send");
  var busy = false;
  var greeted = false;
  var turns = []; // this chat so far, so follow-up questions ("and its fees?") make sense
  var sessionId = "";
  try {
    sessionId = sessionStorage.getItem("bp-ai-session") || "";
    if (!sessionId) {
      sessionId = Math.random().toString(36).slice(2) + Date.now().toString(36);
      sessionStorage.setItem("bp-ai-session", sessionId);
    }
  } catch (e) {
    sessionId = Math.random().toString(36).slice(2);
  }

  // Sit above the site's bottom tab bar on phones.
  function placeAboveTabBar() {
    var bar = document.querySelector(".tabbar");
    var gap = 16;
    if (bar) {
      var cs = getComputedStyle(bar);
      if (cs.display !== "none" && cs.visibility !== "hidden") gap = bar.getBoundingClientRect().height + 12;
    }
    root.style.setProperty("--bpc-bottom", gap + "px");
  }
  placeAboveTabBar();
  window.addEventListener("resize", placeAboveTabBar);
  setTimeout(placeAboveTabBar, 1500);

  function escapeHtml(text) {
    return text.replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  // Small, safe Markdown: paragraphs, "- " lists, tables, **bold**, links.
  function format(text) {
    var html = "";
    var inList = false;
    var inTable = false;
    escapeHtml(text || "").split(/\n/).forEach(function (raw) {
      var line = raw.trim();
      if (/^\|.*\|$/.test(line)) {
        if (/^\|[\s:|-]+\|$/.test(line)) return; // the |---|---| line under the header
        var cells = line.slice(1, -1).split("|").map(function (c) { return c.trim().replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>"); });
        if (!inTable) {
          if (inList) { html += "</ul>"; inList = false; }
          html += '<table class="bpc-table"><tr>' + cells.map(function (c) { return "<th>" + c + "</th>"; }).join("") + "</tr>";
          inTable = true;
        } else {
          html += "<tr>" + cells.map(function (c) { return "<td>" + c + "</td>"; }).join("") + "</tr>";
        }
        return;
      }
      if (inTable) { html += "</table>"; inTable = false; }
      line = line
        .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
        .replace(/(^|[\s(])\*([^*\s][^*]*?)\*(?=[\s).,]|$)/g, "$1<em>$2</em>")
        .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
        .replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>');
      var item = line.match(/^(?:[-*\u2022]|\d+[.)])\s+(.*)$/);
      if (item) {
        if (!inList) { html += "<ul>"; inList = true; }
        html += "<li>" + item[1] + "</li>";
        return;
      }
      if (inList) { html += "</ul>"; inList = false; }
      if (line) html += "<p>" + line.replace(/^#+\s*/, "") + "</p>";
    });
    if (inList) html += "</ul>";
    if (inTable) html += "</table>";
    return html;
  }

  function add(kind, html) {
    var el = document.createElement("div");
    el.className = "bpc-msg " + (kind === "user" ? "bpc-user" : "bpc-bot");
    el.innerHTML = html;
    log.appendChild(el);
    log.scrollTop = log.scrollHeight;
    return el;
  }

  function greet() {
    if (greeted) return;
    greeted = true;
    add("bot", "<p>Hi! I can answer questions about NEET, MBBS in India and abroad, NMC rules, and the fees, seats and closing ranks of colleges listed on this site.</p>");
    var chips = document.createElement("div");
    chips.className = "bpc-chips";
    ["What is FMGL?", "Is NEET needed for MBBS abroad?", "What are the NEET UG eligibility rules?"].forEach(function (q) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "bpc-chip";
      b.textContent = q;
      b.addEventListener("click", function () { chips.remove(); ask(q); });
      chips.appendChild(b);
    });
    log.appendChild(chips);
  }

  function open() {
    panel.hidden = false;
    launch.hidden = true;
    launch.setAttribute("aria-expanded", "true");
    greet();
    input.focus();
  }

  function close() {
    panel.hidden = true;
    launch.hidden = false;
    launch.setAttribute("aria-expanded", "false");
    launch.focus();
  }

  function ask(question) {
    question = (question || "").trim();
    if (!question || busy) return;
    busy = true;
    send.disabled = true;
    add("user", "<p>" + escapeHtml(question) + "</p>");
    var typing = add("bot", '<span class="bpc-typing" aria-label="Thinking"><span></span><span></span><span></span></span>');

    fetch(api + "/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question: question,
        history: turns.slice(-6),
        session_id: sessionId,
        page: location.pathname,
      }),
    })
      .then(function (res) {
        return res.json().catch(function () { return {}; }).then(function (body) {
          if (!res.ok) throw new Error((body && body.detail && typeof body.detail === "string") ? body.detail : "The counsellor could not answer just now. Please try again.");
          return body;
        });
      })
      .then(function (body) {
        var answer = body.answer || "Sorry, I have no answer for that.";
        turns.push({ role: "user", text: question.slice(0, 500) }, { role: "bot", text: answer.slice(0, 1500) });
        var html = format(answer);
        if (body.handoff_required) {
          var external = /^https?:/.test(contactUrl) ? ' target="_blank" rel="noopener"' : "";
          html += '<a class="bpc-cta" href="' + escapeHtml(contactUrl) + '"' + external + ">Talk to a counsellor</a>";
        }
        typing.innerHTML = html;
      })
      .catch(function (err) {
        typing.innerHTML = "<p>" + escapeHtml(err.message || "Network problem. Please try again.") + "</p>";
      })
      .then(function () {
        busy = false;
        send.disabled = false;
        log.scrollTop = log.scrollHeight;
        input.focus();
      });
  }

  launch.addEventListener("click", open);
  closeBtn.addEventListener("click", close);
  panel.addEventListener("keydown", function (e) { if (e.key === "Escape") close(); });
  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var q = input.value;
    input.value = "";
    ask(q);
  });
  // Grow with the text, up to 120px; scroll only after that.
  input.addEventListener("input", function () {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight + 2, 120) + "px";
    input.style.overflowY = input.scrollHeight > 118 ? "auto" : "hidden";
  });
  input.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      form.requestSubmit ? form.requestSubmit() : form.dispatchEvent(new Event("submit"));
    }
  });
})();
