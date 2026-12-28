// Reusable browse execute script for sending a WhatsApp Web message safely.
// Configure via `state.req = { chat, text, waitSec? }`
// or by prepending `const REQ = { ... };` when piping via `--file -`.

const usingStateReq = typeof REQ === "undefined" || !REQ;
const req = usingStateReq ? (state.req || {}) : REQ;

const targetChat = typeof req.chat === "string" ? req.chat.trim() : "";
const text = typeof req.text === "string" ? req.text.replace(/\r\n?/g, "\n").trim() : "";
const waitSec = Number.isFinite(req.waitSec) && req.waitSec > 0 ? req.waitSec : 45;

if (!targetChat || !text) {
  if (usingStateReq) state.req = null;
  return {
    status: "invalid_request",
    error: "Both non-empty `chat` and `text` are required.",
    requested: { chat: targetChat, hasText: Boolean(text) },
  };
}

if (!page.url().includes("web.whatsapp.com")) {
  await page.goto("https://web.whatsapp.com", { waitUntil: "domcontentloaded", timeout: 60000 });
}

// Wait for #pane-side (ready) or QR login canvas (logged out).
const deadline = Date.now() + waitSec * 1000;
let readiness = { ready: false, qr: false, progress: "" };
while (Date.now() < deadline) {
  readiness = await page.evaluate(() => {
    const ready = Boolean(document.querySelector("#pane-side"));
    const qr = !ready && Boolean(document.querySelector('canvas[aria-label], [data-ref] canvas'));
    const progress = ready ? "" : (document.body?.innerText || "").replace(/\s+/g, " ").trim().slice(0, 200);
    return { ready, qr, progress };
  });
  if (readiness.ready || readiness.qr) break;
  await page.waitForTimeout(2000);
}

if (readiness.qr) {
  return { status: "qr_required", url: page.url() };
}
if (!readiness.ready) {
  // Keep state.req intact so the caller can retry once sync finishes.
  return { status: "loading", progress: readiness.progress, url: page.url() };
}

if (usingStateReq) {
  state.req = null;
}

const normTitle = (s) => (s || "").replace(/\uFE0F/g, "").trim().toLowerCase();
const eqCi = (a, b) => Boolean(a && b) && normTitle(a) === normTitle(b);

const getActiveHeader = () => page.evaluate(() => {
  const header = document.querySelector("#main header");
  if (!header) return "";
  const titleEl = header.querySelector("span[title]") || header.querySelector('span[dir="auto"]');
  if (!titleEl) return "";
  const clone = titleEl.cloneNode(true);
  for (const img of clone.querySelectorAll("img[alt]")) {
    img.replaceWith(img.getAttribute("alt") || "");
  }
  return (titleEl.getAttribute("title") || "").trim() || (clone.textContent || "").trim();
});

const listSidebarChats = () => page.evaluate(() => {
  const seen = new Set();
  const out = [];
  for (const row of document.querySelectorAll('#pane-side [role="listitem"], #pane-side [role="row"]')) {
    const span = row.querySelector("span[title]");
    if (!span) continue;
    const title = (span.getAttribute("title") || "").trim();
    if (!title || seen.has(title)) continue;
    seen.add(title);
    const lines = (row.innerText || "").split("\n").map((s) => s.trim()).filter(Boolean);
    out.push({ title, preview: lines.slice(1, 3).join(" | ").slice(0, 160) });
    if (out.length >= 30) break;
  }
  return out;
});

const clearSidebarSearch = async () => {
  const searchBox = page.locator('#side [contenteditable="true"][role="textbox"]').first();
  if (await searchBox.count() === 0) return;
  const hasText = await searchBox.evaluate((el) => (el.innerText || "").trim().length > 0);
  if (!hasText) return;
  const clearBtn = page.locator('#side button[aria-label*="Cancel"], #side button[aria-label*="Clear"], #side button[aria-label*="Cancelar"], #side button[aria-label*="Borrar"], #side [data-icon="x-alt"], #side [data-icon="back"]').first();
  if (await clearBtn.count() > 0) {
    await clearBtn.click();
  } else {
    await searchBox.click();
    await page.keyboard.press("ControlOrMeta+A");
    await page.keyboard.press("Backspace");
  }
  await page.waitForTimeout(300);
};

let activeChat = await getActiveHeader();
let expectedHeader = targetChat;

// Only skip switching if the currently open chat is an exact (normalized) match.
if (!eqCi(activeChat, targetChat)) {
  const markMatchInSidebar = (name) => page.evaluate((wanted) => {
    for (const prev of document.querySelectorAll("[data-wa-target]")) {
      prev.removeAttribute("data-wa-target");
    }
    const norm = (s) => (s || "").replace(/\uFE0F/g, "").trim().toLowerCase();
    const w = norm(wanted);
    const candidates = [];
    for (const row of document.querySelectorAll('#pane-side [role="listitem"], #pane-side [role="row"]')) {
      const span = row.querySelector("span[title]");
      if (!span) continue;
      const title = (span.getAttribute("title") || "").trim();
      if (title) candidates.push({ span, title });
    }
    const pick =
      candidates.find((c) => norm(c.title) === w) ||
      candidates.find((c) => norm(c.title).includes(w));
    if (!pick) return null;
    pick.span.setAttribute("data-wa-target", "1");
    return pick.title;
  }, name);

  let usedSearch = false;
  let matchedTitle = await markMatchInSidebar(targetChat);

  if (!matchedTitle) {
    const searchBox = page.locator('#side [contenteditable="true"][role="textbox"]').first();
    if (await searchBox.count() > 0) {
      usedSearch = true;
      await searchBox.click();
      await page.keyboard.press("ControlOrMeta+A");
      await page.keyboard.press("Backspace");
      await page.keyboard.insertText(targetChat);
      await page.waitForTimeout(1000);
      matchedTitle = await markMatchInSidebar(targetChat);
    }
  }

  if (!matchedTitle) {
    if (usedSearch) await clearSidebarSearch();
    return {
      status: "chat_not_found",
      requested: targetChat,
      visibleChats: await listSidebarChats(),
    };
  }

  // Click via Playwright locator so WhatsApp's React handler opens #main.
  await page.locator('[data-wa-target="1"]').first().click();
  await page.evaluate(() => {
    for (const el of document.querySelectorAll("[data-wa-target]")) {
      el.removeAttribute("data-wa-target");
    }
  });

  const openDeadline = Date.now() + 10000;
  while (Date.now() < openDeadline) {
    activeChat = await getActiveHeader();
    if (eqCi(activeChat, matchedTitle)) break;
    await page.waitForTimeout(300);
  }

  if (usedSearch) await clearSidebarSearch();

  expectedHeader = matchedTitle;
  if (!eqCi(activeChat, matchedTitle)) {
    return {
      status: "chat_open_failed",
      requested: targetChat,
      matchedTitle,
      activeChat,
    };
  }
}

const composer = page.locator('#main footer [contenteditable="true"][role="textbox"]').first();
await composer.waitFor({ state: "visible", timeout: 5000 }).catch(() => {});
if (await composer.count() === 0) {
  return {
    status: "composer_not_found",
    requested: targetChat,
    activeChat: await getActiveHeader(),
  };
}

// Hard header guard right before typing.
activeChat = await getActiveHeader();
if (!eqCi(activeChat, expectedHeader)) {
  return {
    status: "aborted_wrong_header",
    requested: targetChat,
    expectedHeader,
    activeChat,
  };
}

const priorOutIds = await page.evaluate(() =>
  [...document.querySelectorAll("#main [data-id]")]
    .filter((el) => !el.parentElement?.closest("[data-id]"))
    .filter((row) => {
      const id = row.getAttribute("data-id") || "";
      return Boolean(
        row.closest(".message-out") ||
        row.querySelector(".message-out") ||
        row.querySelector('[data-icon="tail-out"]') ||
        id.startsWith("true_") ||
        row.closest('[data-id^="true_"]')
      );
    })
    .map((row) => row.getAttribute("data-id") || "")
    .filter(Boolean)
);

await composer.click();

const paragraphs = text.split("\n\n");
for (let p = 0; p < paragraphs.length; p++) {
  if (p > 0) {
    // Always press Shift+Enter twice unconditionally for a blank line between paragraphs.
    // Never gate on composer.innerText: Lexical reports "\n\n" for a single Shift+Enter.
    await page.keyboard.press("Shift+Enter");
    await page.keyboard.press("Shift+Enter");
  }
  const lines = paragraphs[p].split("\n");
  for (let l = 0; l < lines.length; l++) {
    if (l > 0) {
      await page.keyboard.press("Shift+Enter");
    }
    if (lines[l]) {
      await page.keyboard.insertText(lines[l]);
    }
  }
}

await page.keyboard.press("Enter");

// Poll #main outbound messages for delivery confirmation (up to ~5s).
const verifyDeadline = Date.now() + 5000;
let verification = {
  verified: false,
  messageId: null,
  delivery: "not_found",
  indicator: null,
  meta: "",
  textSnippet: "",
};

while (Date.now() < verifyDeadline) {
  verification = await page.evaluate(({ sentText, priorIds }) => {
    const prior = new Set(priorIds);
    const normWs = (s) => (s || "").replace(/\uFE0F/g, "").replace(/\s+/g, " ").trim();
    const stripFmt = (s) => s.replace(/[*_~`]/g, "");
    const expectedNorm = normWs(sentText);
    const expectedPlain = stripFmt(expectedNorm);

    const extractTextWithEmoji = (el) => {
      const clone = el.cloneNode(true);
      for (const img of clone.querySelectorAll("img[alt]")) {
        img.replaceWith(img.getAttribute("alt") || "");
      }
      return (clone.textContent || "").trim();
    };

    const rows = [...document.querySelectorAll("#main [data-id]")].filter(
      (el) => !el.parentElement?.closest("[data-id]")
    );

    const outRows = rows.filter((row) => {
      const id = row.getAttribute("data-id") || "";
      if (!id) return false;
      return Boolean(
        row.closest(".message-out") ||
        row.querySelector(".message-out") ||
        row.querySelector('[data-icon="tail-out"]') ||
        id.startsWith("true_") ||
        row.closest('[data-id^="true_"]')
      );
    });

    const inspectRow = (row) => {
      const id = row.getAttribute("data-id") || "";
      const spans = [...row.querySelectorAll("span.selectable-text")].filter(
        (s) => !s.parentElement?.closest("span.selectable-text")
      );
      const raw = spans.length > 0
        ? spans.map(extractTextWithEmoji).filter(Boolean).join(" ")
        : extractTextWithEmoji(row);
      const rowNorm = normWs(raw);
      const matches = rowNorm.includes(expectedNorm) ||
        (expectedPlain.length > 0 && stripFmt(rowNorm).includes(expectedPlain));
      if (!matches) return null;

      const dblCheck = row.querySelector('[data-icon="msg-dblcheck"]');
      const singleCheck = row.querySelector('[data-icon="msg-check"]');
      const pendingIcon = row.querySelector('[data-icon="msg-time"]');
      const labels = [...row.querySelectorAll("[aria-label]")]
        .map((el) => (el.getAttribute("aria-label") || "").trim())
        .filter(Boolean);

      const readLabel = labels.find((l) => /\b(read|le[ií]do)\b/i.test(l));
      const deliveredLabel = labels.find((l) => /\b(delivered|entregado)\b/i.test(l));
      const sentLabel = labels.find((l) => /\b(sent|enviado)\b/i.test(l));
      const pendingLabel = labels.find((l) => /\b(pending|pendiente)\b/i.test(l));

      let delivery = "unknown";
      let indicator = null;
      if (readLabel) {
        delivery = "read";
        indicator = readLabel;
      } else if (dblCheck || deliveredLabel) {
        delivery = "delivered";
        indicator = deliveredLabel || "msg-dblcheck";
      } else if (singleCheck || sentLabel) {
        delivery = "sent";
        indicator = sentLabel || "msg-check";
      } else if (pendingIcon || pendingLabel) {
        delivery = "pending";
        indicator = pendingLabel || "msg-time";
      }

      const preEl = row.querySelector("[data-pre-plain-text]");
      const meta = preEl ? (preEl.getAttribute("data-pre-plain-text") || "").trim() : "";

      return {
        verified: delivery === "sent" || delivery === "delivered" || delivery === "read",
        messageId: id,
        delivery,
        indicator,
        meta,
        textSnippet: rowNorm.slice(0, 160),
      };
    };

    for (let i = outRows.length - 1; i >= 0; i--) {
      const id = outRows[i].getAttribute("data-id") || "";
      if (prior.has(id)) continue;
      const res = inspectRow(outRows[i]);
      if (res) return res;
    }

    return {
      verified: false,
      messageId: null,
      delivery: "not_found",
      indicator: null,
      meta: "",
      textSnippet: "",
    };
  }, { sentText: text, priorIds: priorOutIds });

  if (verification.verified) break;
  await page.waitForTimeout(300);
}

return {
  status: verification.verified ? "sent" : "send_unverified",
  activeChat,
  verification,
};
