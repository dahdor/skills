// Reusable browse execute script for reading WhatsApp Web chats and media.
// Configure via `state.req = { chat?, scrolls?, images?, maxImages?, imagePrefix?, waitSec? }`
// or by prepending `const REQ = { ... };` when piping via `--file -`.

const usingStateReq = typeof REQ === "undefined" || !REQ;
const req = usingStateReq ? (state.req || {}) : REQ;

const targetChat = typeof req.chat === "string" ? req.chat.trim() : "";
const maxScrolls = Number.isInteger(req.scrolls) && req.scrolls >= 0 ? req.scrolls : 6;
const captureImages = Boolean(req.images);
const maxImages = Number.isInteger(req.maxImages) && req.maxImages > 0 ? req.maxImages : 8;
const imagePrefix = (typeof req.imagePrefix === "string" && req.imagePrefix.trim())
  ? req.imagePrefix.replace(/[^a-zA-Z0-9_-]/g, "_")
  : "wa_img";
const waitSec = Number.isFinite(req.waitSec) && req.waitSec > 0 ? req.waitSec : 45;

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

if (!targetChat) {
  return {
    status: "ready",
    activeChat: await getActiveHeader(),
    chats: await listSidebarChats(),
  };
}

const normTitle = (s) => (s || "").replace(/\uFE0F/g, "").trim().toLowerCase();
const eqCi = (a, b) => Boolean(a && b) && normTitle(a) === normTitle(b);
const sidebarSearchSelector = '#side input[role="textbox"], #side [contenteditable="true"][role="textbox"], #side input[type="text"], #side input[type="search"]';

const clearSidebarSearch = async () => {
  const searchBox = page.locator(sidebarSearchSelector).first();
  if (await searchBox.count() === 0) return;
  const hasText = await searchBox.evaluate((el) => (el.value || el.innerText || "").trim().length > 0);
  if (!hasText) return;
  const clearBtn = page.locator('#side button[aria-label*="Cancel"], #side button[aria-label*="Clear"], #side button[aria-label*="Cancelar"], #side button[aria-label*="Borrar"], #side [data-icon="x-alt"], #side [data-icon="back"]').first();
  if (await clearBtn.count() > 0 && await clearBtn.isVisible().catch(() => false)) {
    await clearBtn.click();
  } else {
    await searchBox.click();
    await page.keyboard.press("ControlOrMeta+A");
    await page.keyboard.press("Backspace");
  }
  await page.waitForTimeout(300);
};

let activeChat = await getActiveHeader();

// Only skip switching if the currently open chat is an exact (case-insensitive) match.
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
    const searchBox = page.locator(sidebarSearchSelector).first();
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

  if (!eqCi(activeChat, matchedTitle)) {
    return {
      status: "chat_open_failed",
      requested: targetChat,
      matchedTitle,
      activeChat,
    };
  }
}

const scrollMain = (mode, amount) => page.evaluate(({ mode: m, amount: dy }) => {
  const main = document.querySelector("#main");
  if (!main) return null;
  let scroller = null;
  let bestOverflow = 0;
  for (const el of main.querySelectorAll("div")) {
    const oy = getComputedStyle(el).overflowY;
    const overflow = el.scrollHeight - el.clientHeight;
    if ((oy === "auto" || oy === "scroll") && overflow > bestOverflow) {
      scroller = el;
      bestOverflow = overflow;
    }
  }
  if (!scroller) return null;
  if (m === "bottom") scroller.scrollTop = scroller.scrollHeight;
  else if (m === "up") scroller.scrollTop = Math.max(0, scroller.scrollTop - dy);
  else if (m === "set") scroller.scrollTop = dy;
  return { scrollTop: scroller.scrollTop, scrollHeight: scroller.scrollHeight, clientHeight: scroller.clientHeight };
}, { mode, amount });

const downBtn = page.locator('#main button[aria-label*="Scroll to bottom"], #main button[aria-label*="Desplazarse hacia abajo"], #main [role="button"][aria-label*="Scroll to bottom"], #main [role="button"][aria-label*="Desplazarse hacia abajo"]').first();
if (await downBtn.count() > 0) {
  await downBtn.click().catch(() => {});
  await page.waitForTimeout(300);
}
await scrollMain("bottom", 0);
await page.evaluate(() => {
  const rows = document.querySelectorAll("#main [data-id]");
  const last = rows[rows.length - 1];
  if (last) last.scrollIntoView({ block: "end" });
});
for (let i = 0; i < 6; i++) {
  const tailVirt = await page.evaluate(() => {
    const rows = document.querySelectorAll("#main [data-id]");
    const last = rows[rows.length - 1];
    return Boolean(last && last.querySelector('[data-virtualized="true"]'));
  });
  if (!tailVirt) break;
  await page.waitForTimeout(300);
}
await page.waitForTimeout(300);

let nextCapId = 1;

const readViewport = (startCapId) => page.evaluate((capStart) => {
  const main = document.querySelector("#main");
  if (!main) return { scrollTop: 0, scrollHeight: 0, clientHeight: 0, messages: [], images: [], nextCapId: capStart };

  for (const old of main.querySelectorAll("[data-wa-cap]")) {
    old.removeAttribute("data-wa-cap");
  }

  let scroller = null;
  let bestOverflow = 0;
  for (const el of main.querySelectorAll("div")) {
    const oy = getComputedStyle(el).overflowY;
    const overflow = el.scrollHeight - el.clientHeight;
    if ((oy === "auto" || oy === "scroll") && overflow > bestOverflow) {
      scroller = el;
      bestOverflow = overflow;
    }
  }

  const scope = scroller || main;
  const rows = [...scope.querySelectorAll("[data-id]")].filter(
    (el) => !el.parentElement?.closest("[data-id]")
  );
  const messages = [];
  const images = [];
  const seenImgSrc = new Set();
  let capId = capStart;

  for (const row of rows) {
    const id = row.getAttribute("data-id") || "";
    if (!id) continue;
    if (row.querySelector('[data-virtualized="true"]')) continue;
    const hasDeliveryIndicator = Boolean(
      row.querySelector('[data-icon="msg-dblcheck"], [data-icon="msg-check"], [data-icon="msg-time"]') ||
      [...row.querySelectorAll("[aria-label]")].some((el) => {
        const lbl = (el.getAttribute("aria-label") || "").trim();
        return /\b(sent|delivered|read|pending|enviado|entregado|le[ií]do|pendiente)\b/i.test(lbl) && !/\bread\s+more\b/i.test(lbl);
      })
    );
    const isOut = Boolean(
      row.closest(".message-out") ||
      row.querySelector(".message-out") ||
      row.querySelector('[data-icon="tail-out"]') ||
      id.startsWith("true_") ||
      row.closest('[data-id^="true_"]') ||
      hasDeliveryIndicator
    );
    const isIn = Boolean(
      row.closest(".message-in") ||
      row.querySelector(".message-in") ||
      row.querySelector('[data-icon="tail-in"]') ||
      id.startsWith("false_") ||
      row.closest('[data-id^="false_"]')
    );
    const direction = isOut ? "out" : (isIn ? "in" : "sys");

    const hasAudio = Boolean(
      row.querySelector('[data-icon="audio-play"], [data-icon="audio-pause"], [aria-label*="Play voice"], [aria-label*="Reproducir mensaje de voz"], audio')
    );

    const preEl = row.querySelector("[data-pre-plain-text]");
    const meta = preEl ? (preEl.getAttribute("data-pre-plain-text") || "").trim() : "";

    const textParts = [...row.querySelectorAll("span.selectable-text")]
      .map((s) => (s.innerText || "").trim())
      .filter(Boolean);
    const dedupText = [...new Set(textParts)].join("\n");
    const fallbackText = (row.innerText || "").trim();
    const text = (dedupText || fallbackText).slice(0, 2000);

    // Pick the largest visible full-size <img> per unique blob src to skip blurred previews.
    const bestImgBySrc = new Map();
    for (const img of row.querySelectorAll('img[src^="blob:https://web.whatsapp.com/"]')) {
      const src = img.getAttribute("src") || "";
      if (!src || seenImgSrc.has(src)) continue;
      if (img.naturalWidth < 150) continue;
      const rect = img.getBoundingClientRect();
      if (rect.width < 120 || rect.height < 80) continue;
      const area = rect.width * rect.height;
      const prev = bestImgBySrc.get(src);
      if (!prev || area > prev.area) {
        bestImgBySrc.set(src, { img, area });
      }
    }

    let rowImgCount = 0;
    for (const [src, entry] of bestImgBySrc.entries()) {
      seenImgSrc.add(src);
      rowImgCount += 1;
      const tag = String(capId++);
      entry.img.setAttribute("data-wa-cap", tag);
      images.push({ src, capId: tag, messageId: id, meta });
    }

    messages.push({
      id,
      direction,
      meta,
      text,
      imageCount: rowImgCount,
      hasAudio,
    });
  }

  return {
    scrollTop: scroller ? scroller.scrollTop : 0,
    scrollHeight: scroller ? scroller.scrollHeight : 0,
    clientHeight: scroller ? scroller.clientHeight : 0,
    messages,
    images,
    nextCapId: capId,
  };
}, startCapId);

const byId = new Map();
let orderedIds = [];
const capturedSrc = new Set();
const savedImages = [];

const mergeOrder = (existing, passIds) => {
  if (existing.length === 0) return [...passIds];
  const seen = new Set(existing);
  const firstOverlapIdx = passIds.findIndex((id) => seen.has(id));
  if (firstOverlapIdx === -1) {
    // Disjoint upward chunk belongs before existing messages.
    return [...passIds, ...existing];
  }
  const result = [...existing];
  const leadingNew = passIds.slice(0, firstOverlapIdx).filter((id) => !seen.has(id));
  if (leadingNew.length > 0) {
    result.unshift(...leadingNew);
    for (const id of leadingNew) seen.add(id);
  }
  let anchor = passIds[firstOverlapIdx];
  for (let i = firstOverlapIdx + 1; i < passIds.length; i++) {
    const id = passIds[i];
    if (seen.has(id)) {
      anchor = id;
    } else {
      const idx = result.indexOf(anchor);
      if (idx >= 0) result.splice(idx + 1, 0, id);
      else result.push(id);
      seen.add(id);
      anchor = id;
    }
  }
  return result;
};

for (let step = 0; step <= maxScrolls; step++) {
  const snap = await readViewport(nextCapId);
  nextCapId = snap.nextCapId;

  const passIds = [];
  for (const m of snap.messages) {
    passIds.push(m.id);
    const prev = byId.get(m.id);
    if (!prev) {
      byId.set(m.id, m);
    } else {
      byId.set(m.id, {
        id: m.id,
        direction: prev.direction !== "sys" ? prev.direction : m.direction,
        meta: prev.meta || m.meta,
        text: m.text.length >= prev.text.length ? m.text : prev.text,
        imageCount: Math.max(prev.imageCount, m.imageCount),
        hasAudio: Boolean(prev.hasAudio || m.hasAudio),
      });
    }
  }
  orderedIds = mergeOrder(orderedIds, passIds);

  if (captureImages && savedImages.length < maxImages) {
    const savedScrollTop = snap.scrollTop;
    let movedScroll = false;
    for (const img of snap.images) {
      if (savedImages.length >= maxImages) break;
      if (capturedSrc.has(img.src)) continue;
      const loc = page.locator(`#main img[data-wa-cap="${img.capId}"]`).first();
      if (await loc.count() === 0) continue;
      const idx = savedImages.length + 1;
      const fileName = `${imagePrefix}_${String(idx).padStart(2, "0")}.png`;
      const outPath = files.path(fileName);
      try {
        await loc.evaluate((el) => el.scrollIntoView({ block: "center" }));
        movedScroll = true;
        await page.waitForTimeout(150);
        await loc.screenshot({ path: outPath });
        capturedSrc.add(img.src);
        savedImages.push({ index: idx, path: outPath, messageId: img.messageId, meta: img.meta });
      } catch (err) {
        console.warn(`image capture skipped (${fileName}): ${err.message}`);
      }
    }
    if (movedScroll) {
      await scrollMain("set", savedScrollTop);
    }
  }

  if (step === maxScrolls || snap.scrollTop <= 0 || snap.clientHeight <= 0) break;

  const delta = Math.max(300, Math.floor(snap.clientHeight * 0.75));
  await scrollMain("up", delta);
  await page.waitForTimeout(600);
}

await page.evaluate(() => {
  for (const el of document.querySelectorAll("[data-wa-cap]")) {
    el.removeAttribute("data-wa-cap");
  }
});

return {
  status: "ready",
  activeChat,
  messageCount: orderedIds.length,
  messages: orderedIds.map((id) => byId.get(id)),
  savedImages,
};
