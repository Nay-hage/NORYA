const state = { offset: 0, limit: 12, loading: false, asking: false, latestFrameId: null, latestFrameSignature: null };
const authenticationState = {
  required: false,
  authenticated: false,
  administrator: false,
  deviceId: null,
  csrfToken: null,
  expiresAt: null,
  administratorExpiresAt: null,
  generation: 0,
  expiryTimer: null,
  administratorExpiryTimer: null,
  dashboardStarted: false,
};
const privacyState = {
  unlocked: false,
  retentionPreview: null,
  qaRetentionPreview: null,
  restoreFile: null,
  restoreValidated: false,
  providerSettings: null,
  providerBusy: false,
};
const qaHistoryState = { offset: 0, limit: 10, total: 0, loading: false };
const frameViewerState = {
  frames: new Map(),
  currentId: null,
  scale: 1,
  offsetX: 0,
  offsetY: 0,
  activePointer: null,
  lastPointerX: 0,
  lastPointerY: 0,
  previousFocus: null,
  metadataRequests: new Map(),
};
const liveViewer = {
  peer: null,
  sessionId: null,
  viewerId: null,
  connecting: false,
  statusChecking: false,
  generation: 0,
  lastVideoFrameAt: 0,
  frameTimeout: null,
  retryAfter: 0,
  statsChecking: false,
  browserStatsSample: null,
  serverSource: null,
  recoveryTimer: null,
};
const DASHBOARD_VIEWER_RECOVERY_MS = 10000;
const DASHBOARD_VIEWS = new Set(["dashboard", "ask", "settings"]);
const DASHBOARD_HASH_VIEWS = Object.freeze({
  dashboard: "dashboard",
  overview: "dashboard",
  timeline: "dashboard",
  search: "dashboard",
  "live-monitor": "dashboard",
  ask: "ask",
  "qa-history": "ask",
  settings: "settings",
  privacy: "settings",
});
let activeDashboardView = null;

const byId = (id) => document.getElementById(id);
const t = (message) => window.NoryaI18n?.t(message) || message;
const dashboardLocale = () => window.NoryaI18n?.locale || "en";
const localized = (english, french, arabic) => ({ fr: french, ar: arabic }[dashboardLocale()] || english);

class DashboardRequestError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "DashboardRequestError";
    this.status = status;
  }
}

async function secureFetch(url, options = {}) {
  const requestOptions = { ...options };
  const skipAuthenticationRecovery = requestOptions.skipAuthenticationRecovery === true;
  const allowSessionChange = requestOptions.allowSessionChange === true;
  delete requestOptions.skipAuthenticationRecovery;
  delete requestOptions.allowSessionChange;
  const sessionGeneration = authenticationState.generation;
  const method = (requestOptions.method || "GET").toUpperCase();
  const headers = new Headers(requestOptions.headers || {});
  if (
    !["GET", "HEAD", "OPTIONS"].includes(method)
    && authenticationState.csrfToken
  ) {
    headers.set("X-CSRF-Token", authenticationState.csrfToken);
  }
  const response = await fetch(url, {
    ...requestOptions,
    credentials: "same-origin",
    cache: requestOptions.cache || "no-store",
    headers,
  });
  if (response.status === 401 && !skipAuthenticationRecovery) {
    await reconcileAuthenticationAfterUnauthorized();
  }
  if (!allowSessionChange && sessionGeneration !== authenticationState.generation) {
    throw new DashboardRequestError(
      "The dashboard session changed before the request completed. Please try again.",
      401,
    );
  }
  return response;
}

async function requestJson(url, options = {}) {
  const headers = new Headers(options.headers || {});
  headers.set("Accept", "application/json");
  const response = await secureFetch(url, { ...options, headers });
  let payload = null;
  try {
    payload = await response.json();
  } catch (_) {
    payload = null;
  }
  if (!response.ok) {
    const detail = payload && typeof payload.detail === "string" ? payload.detail : "The request could not be completed.";
    throw new DashboardRequestError(detail, response.status);
  }
  return payload;
}

function providerErrorMessage(error) {
  const message = String(error?.message || "").toLowerCase();
  if (message.includes("consent")) {
    return localized(
      "OpenAI requires explicit cloud-processing consent. Local Qwen remains available.",
      "OpenAI nécessite un consentement explicite au traitement cloud. Qwen local reste disponible.",
      "يتطلب OpenAI موافقة صريحة على المعالجة السحابية. يبقى Qwen المحلي متاحًا.",
    );
  }
  if (message.includes("not configured")) {
    return localized(
      "OpenAI is not configured on this server. Local Qwen remains available.",
      "OpenAI n’est pas configuré sur ce serveur. Qwen local reste disponible.",
      "لم يتم إعداد OpenAI على هذا الخادم. يبقى Qwen المحلي متاحًا.",
    );
  }
  if (message.includes("usage limit") || message.includes("spending limit")) {
    return localized(
      "The configured cloud spending or request limit was reached. Select Local Qwen or try again after the limit resets.",
      "La limite de dépenses ou de requêtes cloud est atteinte. Sélectionnez Qwen local ou réessayez après sa réinitialisation.",
      "تم بلوغ حد الإنفاق أو الطلبات السحابية. اختر Qwen المحلي أو حاول بعد إعادة تعيين الحد.",
    );
  }
  if (message.includes("rate limited")) {
    return localized(
      "The cloud provider is temporarily rate limited. Try again later or select Local Qwen.",
      "Le fournisseur cloud limite temporairement les requêtes. Réessayez plus tard ou sélectionnez Qwen local.",
      "يفرض المزوّد السحابي حدًا مؤقتًا على الطلبات. حاول لاحقًا أو اختر Qwen المحلي.",
    );
  }
  if (message.includes("privacy processing")) {
    return localized(
      "Cloud privacy preparation failed, so no image was sent.",
      "La préparation de confidentialité cloud a échoué ; aucune image n’a été envoyée.",
      "فشل إعداد الخصوصية السحابي، لذلك لم تُرسل أي صورة.",
    );
  }
  if (message.includes("vision service") || [502, 503, 504].includes(error?.status)) {
    return localized(
      "The selected provider is unavailable. No silent fallback was used.",
      "Le fournisseur sélectionné est indisponible. Aucun basculement silencieux n’a été effectué.",
      "المزوّد المحدد غير متاح. لم يحدث أي تبديل صامت.",
    );
  }
  return error?.message || localized(
    "The provider settings could not be updated.",
    "Les réglages du fournisseur n’ont pas pu être mis à jour.",
    "تعذر تحديث إعدادات المزوّد.",
  );
}

function formatUsdMicrousd(value) {
  if (!Number.isFinite(value)) return "—";
  return new Intl.NumberFormat(dashboardLocale(), {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
  }).format(value / 1000000);
}

function formatTimestamp(value) {
  if (!value) return t("No captures yet");
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(dashboardLocale(), {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function formatBytes(value) {
  if (!Number.isFinite(value) || value < 0) return t("unknown size");
  if (value < 1024) return `${Math.round(value)} B`;
  return `${(value / 1024).toFixed(value >= 102400 ? 0 : 1)} KB`;
}

function formatBitrate(value) {
  if (!Number.isFinite(value) || value < 0) return t("measuring bitrate");
  if (value < 1000000) return `${Math.round(value / 1000)} kbps`;
  return `${(value / 1000000).toFixed(2)} Mbps`;
}

function formatLoss(value) {
  return Number.isFinite(value) ? `${value.toFixed(2)}% ${t("loss")}` : t("loss unknown");
}

function formatRtt(value) {
  return Number.isFinite(value) ? `${value.toFixed(0)} ms RTT` : t("RTT unknown");
}

function setStatus(element, message, error = false) {
  element.textContent = t(message);
  element.classList.toggle("error", error);
}

function dashboardRequestsAllowed() {
  return !authenticationState.required || authenticationState.authenticated;
}

function setSessionStatus(message, mode = "") {
  const status = byId("session-status");
  status.textContent = t(message);
  status.classList.toggle("warning", mode === "warning");
  status.classList.toggle("error", mode === "error");
}

function clearAuthenticationTimers() {
  if (authenticationState.expiryTimer) {
    window.clearTimeout(authenticationState.expiryTimer);
    authenticationState.expiryTimer = null;
  }
  if (authenticationState.administratorExpiryTimer) {
    window.clearTimeout(authenticationState.administratorExpiryTimer);
    authenticationState.administratorExpiryTimer = null;
  }
}

function updateAuthenticatedSessionStatus(mode = "") {
  if (!authenticationState.authenticated || !authenticationState.expiresAt) return;
  const role = authenticationState.administrator
    ? localized("Administrator", "Administrateur", "مسؤول")
    : localized("Trusted browser", "Navigateur de confiance", "متصفح موثوق");
  const roleExpiry = authenticationState.administrator
    ? authenticationState.administratorExpiresAt
    : authenticationState.expiresAt;
  setSessionStatus(`${role} · ${localized("expires", "expire", "تنتهي الصلاحية")} ${formatTimestamp(roleExpiry)}`, mode);
}

function scheduleSessionExpiry() {
  clearAuthenticationTimers();
  const expiresAt = Date.parse(authenticationState.expiresAt || "");
  if (!Number.isFinite(expiresAt)) {
    endAuthenticatedSession("The dashboard session is no longer valid.");
    return;
  }
  const maximumTimerDelay = 24 * 60 * 60 * 1000;
  const checkBrowserExpiry = () => {
    const remaining = expiresAt - Date.now();
    if (remaining <= 0) {
      endAuthenticatedSession("The dashboard session expired. Pair this browser again to continue.");
      return;
    }
    if (remaining <= 120000) updateAuthenticatedSessionStatus("warning");
    const nextBoundary = remaining > 120000 ? remaining - 120000 : remaining;
    authenticationState.expiryTimer = window.setTimeout(
      checkBrowserExpiry,
      Math.min(maximumTimerDelay, nextBoundary),
    );
  };
  checkBrowserExpiry();
  if (authenticationState.administrator && authenticationState.administratorExpiresAt) {
    const administratorExpiresAt = Date.parse(authenticationState.administratorExpiresAt);
    const checkAdministratorExpiry = () => {
      const administratorRemaining = administratorExpiresAt - Date.now();
      if (administratorRemaining <= 0) {
        resetAdministratorAccess("Administrator elevation expired. Ordinary dashboard access remains active.");
        authenticationState.generation += 1;
        updateAuthenticatedSessionStatus();
        return;
      }
      authenticationState.administratorExpiryTimer = window.setTimeout(
        checkAdministratorExpiry,
        Math.min(maximumTimerDelay, administratorRemaining),
      );
    };
    checkAdministratorExpiry();
  }
}

function openPairingDialog(message = "") {
  const gate = byId("auth-gate");
  gate.hidden = false;
  document.body.classList.add("auth-locked");
  byId("app-shell").inert = true;
  byId("auth-cancel").hidden = authenticationState.required;
  setStatus(byId("pairing-status"), message);
  window.setTimeout(() => byId("pairing-code").focus(), 0);
}

function closePairingDialog() {
  byId("auth-gate").hidden = true;
  document.body.classList.remove("auth-locked");
  byId("app-shell").inert = false;
  byId("pairing-code").value = "";
  setStatus(byId("pairing-status"), "");
}

function resetAdministratorAccess(message = "Administrator elevation is required for privacy and data-management controls.") {
  if (authenticationState.administratorExpiryTimer) {
    window.clearTimeout(authenticationState.administratorExpiryTimer);
    authenticationState.administratorExpiryTimer = null;
  }
  authenticationState.administrator = false;
  authenticationState.administratorExpiresAt = null;
  privacyState.unlocked = false;
  privacyState.retentionPreview = null;
  privacyState.qaRetentionPreview = null;
  privacyState.restoreValidated = false;
  privacyState.providerSettings = null;
  privacyState.providerBusy = false;
  byId("administrator-code").value = "";
  setPrivacyControls(false);
  byId("qa-history-list").replaceChildren();
  qaHistoryState.total = 0;
  qaHistoryState.offset = 0;
  updateQuestionHistoryPagination();
  setStatus(byId("privacy-status"), message);
  setStatus(byId("qa-history-status"), "Administrator elevation is required to view protected Q&A history.");
  updateVisionProviderInterface();
}

function clearSensitiveDashboardViews() {
  if (byId("provider-consent-dialog").open) byId("provider-consent-dialog").close();
  closeFrameViewer();
  closeLiveViewer({ notify: false });
  frameViewerState.frames.clear();
  frameViewerState.metadataRequests.clear();
  byId("timeline-grid").replaceChildren();
  byId("search-results").replaceChildren();
  byId("latest-frame").replaceChildren();
  byId("answer-evidence").replaceChildren();
  showAnswerState(
    "idle",
    "Your grounded answer will appear here",
    "NORYA will show uncertainty and supporting evidence when available.",
  );
  resetAdministratorAccess();
}

function endAuthenticatedSession(message) {
  const sessionChanged = authenticationState.authenticated || authenticationState.csrfToken !== null;
  clearAuthenticationTimers();
  authenticationState.authenticated = false;
  authenticationState.administrator = false;
  authenticationState.csrfToken = null;
  authenticationState.deviceId = null;
  authenticationState.expiresAt = null;
  authenticationState.administratorExpiresAt = null;
  if (sessionChanged) authenticationState.generation += 1;
  clearSensitiveDashboardViews();
  byId("auth-logout").hidden = true;
  byId("auth-open").hidden = false;
  setSessionStatus(message, "error");
  if (authenticationState.required) {
    openPairingDialog(message);
  }
}

function applyAuthenticatedSession(session) {
  const sessionChanged = (
    !authenticationState.authenticated
    || authenticationState.deviceId !== session.device_id
    || authenticationState.csrfToken !== session.csrf_token
    || authenticationState.administrator !== (session.administrator === true)
    || authenticationState.administratorExpiresAt !== (session.administrator_expires_at || null)
  );
  authenticationState.authenticated = true;
  authenticationState.administrator = session.administrator === true;
  authenticationState.deviceId = session.device_id;
  authenticationState.csrfToken = session.csrf_token;
  authenticationState.expiresAt = session.expires_at;
  authenticationState.administratorExpiresAt = session.administrator_expires_at || null;
  if (sessionChanged) authenticationState.generation += 1;
  byId("auth-open").hidden = true;
  byId("auth-logout").hidden = false;
  closePairingDialog();
  updateAuthenticatedSessionStatus();
  scheduleSessionExpiry();
  if (authenticationState.administrator) {
    privacyState.unlocked = true;
    setPrivacyControls(true);
    setStatus(
      byId("privacy-status"),
      `Administrator elevation active until ${formatTimestamp(authenticationState.administratorExpiresAt)}.`,
    );
  } else {
    resetAdministratorAccess();
  }
}

async function reconcileAuthenticationAfterUnauthorized() {
  try {
    const response = await fetch("/api/v1/dashboard/auth/session", {
      credentials: "same-origin",
      cache: "no-store",
      headers: { Accept: "application/json" },
    });
    if (response.ok) {
      applyAuthenticatedSession(await response.json());
      return;
    }
  } catch (_) {
    // The generic session-ended state below is deliberately privacy-safe.
  }
  endAuthenticatedSession("The dashboard session expired or was revoked. Pair this browser again to continue.");
}

async function pairDashboardBrowser(event) {
  event.preventDefault();
  const code = byId("pairing-code").value.trim();
  const browserName = byId("browser-name").value.trim();
  if (!/^[0-9]{8}$/.test(code)) {
    setStatus(byId("pairing-status"), "Enter the complete eight-digit pairing code.", true);
    byId("pairing-code").focus();
    return;
  }
  const submit = byId("pairing-submit");
  submit.disabled = true;
  setStatus(byId("pairing-status"), "Pairing this browser securely…");
  try {
    const session = await requestJson("/api/v1/dashboard/auth/pair", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pairing_code: code, browser_name: browserName }),
      skipAuthenticationRecovery: true,
    });
    applyAuthenticatedSession(session);
    startDashboard();
    await refreshAuthenticatedDashboard();
  } catch (error) {
    setStatus(byId("pairing-status"), error.message, true);
  } finally {
    submit.disabled = false;
  }
}

async function logoutDashboard() {
  if (!authenticationState.authenticated) return;
  closeFrameViewer();
  closeLiveViewer();
  try {
    await requestJson("/api/v1/dashboard/auth/logout", {
      method: "POST",
      skipAuthenticationRecovery: true,
    });
  } catch (_) {
    // Local cleanup is still required if the server session already expired.
  }
  endAuthenticatedSession("You are logged out of the dashboard.");
  if (!authenticationState.required) await refreshAuthenticatedDashboard();
}

async function refreshAuthenticatedDashboard() {
  if (!dashboardRequestsAllowed()) return;
  await Promise.all([
    loadOverview(),
    loadTimeline(true),
    loadLatestFrame(),
    loadPrivacyStatus(),
    ...(authenticationState.administrator ? [loadVisionProviderSettings()] : []),
  ]);
  checkLiveCamera();
  if (privacyState.unlocked) loadQuestionHistory(true);
}

function isLegacyDashboardOverview(payload) {
  return Boolean(
    payload
    && typeof payload === "object"
    && Number.isInteger(payload.total_frames)
    && Number.isInteger(payload.total_detections)
    && ["available", "unavailable"].includes(payload.database_status),
  );
}

async function loadDashboardAuthenticationConfiguration() {
  try {
    const configuration = await requestJson(
      "/api/v1/dashboard/auth/configuration",
      { skipAuthenticationRecovery: true },
    );
    return { required: configuration.required === true, legacyTransition: false };
  } catch (error) {
    if (!(error instanceof DashboardRequestError) || error.status !== 404) {
      throw error;
    }

    // A newly served dashboard asset can briefly reach an older backend during
    // deployment. Only enter transition mode after a successful, schema-checked
    // request to an existing sensitive dashboard endpoint. Authentication or
    // transport failures remain fail-closed.
    const overview = await requestJson(
      "/api/v1/dashboard/overview",
      { skipAuthenticationRecovery: true },
    );
    if (!isLegacyDashboardOverview(overview)) {
      throw new DashboardRequestError(
        "The backend returned an invalid compatibility response.",
        502,
      );
    }
    return { required: false, legacyTransition: true };
  }
}

async function initializeAuthentication() {
  let legacyTransition = false;
  try {
    const configuration = await loadDashboardAuthenticationConfiguration();
    authenticationState.required = configuration.required;
    legacyTransition = configuration.legacyTransition;
  } catch (error) {
    authenticationState.required = true;
    setSessionStatus("Authentication status unavailable", "error");
  }

  try {
    const session = await requestJson(
      "/api/v1/dashboard/auth/session",
      { skipAuthenticationRecovery: true },
    );
    applyAuthenticatedSession(session);
    startDashboard();
    await refreshAuthenticatedDashboard();
    return;
  } catch (_) {
    authenticationState.authenticated = false;
    authenticationState.csrfToken = null;
  }

  byId("auth-logout").hidden = true;
  byId("auth-open").hidden = false;
  if (authenticationState.required) {
    setSessionStatus("Pairing required", "warning");
    openPairingDialog("Pair this browser to open the protected dashboard.");
    return;
  }

  setSessionStatus(
    legacyTransition
      ? "Authentication transition mode · backend update pending"
      : "Authentication transition mode",
    "warning",
  );
  startDashboard();
  await refreshAuthenticatedDashboard();
}

function missingImage(message = "Image unavailable") {
  const placeholder = document.createElement("div");
  placeholder.className = "missing-image";
  placeholder.textContent = message;
  return placeholder;
}

function registerFrame(frame) {
  const frameId = Number(frame?.id ?? frame?.frame_id);
  if (!Number.isInteger(frameId) || frameId < 1) return null;
  const existing = frameViewerState.frames.get(frameId) || {};
  const normalized = {
    ...existing,
    ...frame,
    id: frameId,
    timestamp: frame.timestamp || frame.captured_at || existing.timestamp || null,
    image_url: frame.image_url || existing.image_url || `/api/v1/dashboard/frames/${frameId}/image`,
  };
  frameViewerState.frames.set(frameId, normalized);
  return normalized;
}

function knownViewerFrames() {
  return Array.from(frameViewerState.frames.values())
    .filter((frame) => frame.image_available !== false)
    .sort((left, right) => {
      const leftTime = Date.parse(left.timestamp || "") || 0;
      const rightTime = Date.parse(right.timestamp || "") || 0;
      return rightTime - leftTime || right.id - left.id;
    });
}

function hasCompleteFrameMetadata(frame) {
  return Boolean(
    frame
    && Object.prototype.hasOwnProperty.call(frame, "objects")
    && Object.prototype.hasOwnProperty.call(frame, "recognized_text")
    && frame.image_width
    && frame.image_height,
  );
}

async function resolveFrameMetadata(frameId) {
  const known = frameViewerState.frames.get(frameId);
  if (hasCompleteFrameMetadata(known)) return known;
  if (frameViewerState.metadataRequests.has(frameId)) {
    return frameViewerState.metadataRequests.get(frameId);
  }

  const request = (async () => {
    let offset = 0;
    const limit = 50;
    while (true) {
      const page = await requestJson(`/api/v1/dashboard/frames?limit=${limit}&offset=${offset}`);
      page.items.forEach(registerFrame);
      const match = frameViewerState.frames.get(frameId);
      if (hasCompleteFrameMetadata(match) || !page.has_more) return match || null;
      offset += page.items.length;
      if (page.items.length === 0) return match || null;
    }
  })();
  frameViewerState.metadataRequests.set(frameId, request);
  try {
    return await request;
  } finally {
    frameViewerState.metadataRequests.delete(frameId);
  }
}

function updateFrameViewerTransform() {
  const image = byId("frame-viewer-image");
  image.style.transform = `translate3d(${frameViewerState.offsetX}px, ${frameViewerState.offsetY}px, 0) scale(${frameViewerState.scale})`;
  byId("frame-viewer-zoom-level").value = `${Math.round(frameViewerState.scale * 100)}%`;
  byId("frame-viewer-canvas").dataset.pannable = frameViewerState.scale > 1 ? "true" : "false";
}

function setFrameViewerZoom(value) {
  frameViewerState.scale = Math.min(8, Math.max(1, value));
  if (frameViewerState.scale === 1) {
    frameViewerState.offsetX = 0;
    frameViewerState.offsetY = 0;
  }
  updateFrameViewerTransform();
}

function resetFrameViewerView() {
  frameViewerState.scale = 1;
  frameViewerState.offsetX = 0;
  frameViewerState.offsetY = 0;
  frameViewerState.activePointer = null;
  byId("frame-viewer-canvas").dataset.dragging = "false";
  updateFrameViewerTransform();
}

function updateFrameViewerDetails(frame) {
  byId("frame-viewer-title").textContent = `${t("Stored frame")} ${frame.id}`;
  byId("frame-viewer-time").textContent = frame.timestamp
    ? formatTimestamp(frame.timestamp)
    : t("Capture time unavailable");
  byId("frame-viewer-objects").textContent = Object.prototype.hasOwnProperty.call(frame, "objects")
    ? (frame.objects || t("No objects detected"))
    : t("Loading detected objects…");
  byId("frame-viewer-ocr").textContent = Object.prototype.hasOwnProperty.call(frame, "recognized_text")
    ? (frame.recognized_text || t("No OCR text recognized"))
    : t("Loading OCR text…");
  byId("frame-viewer-dimensions").textContent = frame.image_width && frame.image_height
    ? `${frame.image_width} × ${frame.image_height} pixels`
    : t("Reading original image…");
  byId("frame-viewer-size").textContent = Number.isFinite(frame.file_size)
    ? `${formatBytes(frame.file_size)} JPEG`
    : t("Reading JPEG metadata…");
}

function updateFrameViewerNavigation() {
  const frames = knownViewerFrames();
  const index = frames.findIndex((frame) => frame.id === frameViewerState.currentId);
  byId("frame-viewer-previous").disabled = index <= 0;
  byId("frame-viewer-next").disabled = index < 0 || index >= frames.length - 1;
}

function renderFrameViewer(frame) {
  frameViewerState.currentId = frame.id;
  updateFrameViewerDetails(frame);
  updateFrameViewerNavigation();

  const image = byId("frame-viewer-image");
  const status = byId("frame-viewer-image-status");
  image.alt = `${t("Full-resolution stored frame")} ${frame.id}, ${t("captured")} ${frame.timestamp ? formatTimestamp(frame.timestamp) : t("at an unknown time")}`;
  image.dataset.frameId = String(frame.id);
  status.hidden = false;
  status.textContent = t("Loading original stored JPEG…");
  image.removeAttribute("src");
  image.src = frame.image_url || `/api/v1/dashboard/frames/${frame.id}/image`;
}

async function openFrameViewer(frame, trigger = null) {
  const registered = registerFrame(frame);
  if (!registered || registered.image_available === false) return;
  const viewer = byId("frame-viewer");
  if (viewer.hidden) {
    frameViewerState.previousFocus = trigger || document.activeElement;
  }
  viewer.hidden = false;
  document.body.classList.add("modal-open");
  resetFrameViewerView();
  renderFrameViewer(registered);
  byId("frame-viewer-close").focus();

  if (!hasCompleteFrameMetadata(registered)) {
    try {
      const resolved = await resolveFrameMetadata(registered.id);
      if (resolved && frameViewerState.currentId === registered.id) {
        updateFrameViewerDetails(resolved);
        updateFrameViewerNavigation();
      }
    } catch (_) {
      if (frameViewerState.currentId === registered.id) {
        byId("frame-viewer-objects").textContent = t("Frame details unavailable");
        byId("frame-viewer-ocr").textContent = t("Frame details unavailable");
      }
    }
  }
}

function closeFrameViewer() {
  const viewer = byId("frame-viewer");
  if (viewer.hidden) return;
  viewer.hidden = true;
  document.body.classList.remove("modal-open");
  byId("frame-viewer-image").removeAttribute("src");
  frameViewerState.currentId = null;
  resetFrameViewerView();
  const previousFocus = frameViewerState.previousFocus;
  frameViewerState.previousFocus = null;
  if (previousFocus && document.contains(previousFocus)) previousFocus.focus();
}

function navigateFrameViewer(direction) {
  const frames = knownViewerFrames();
  const index = frames.findIndex((frame) => frame.id === frameViewerState.currentId);
  const target = frames[index + direction];
  if (!target) return;
  resetFrameViewerView();
  renderFrameViewer(target);
}

function frameCard(frame) {
  registerFrame(frame);
  const card = document.createElement("article");
  card.className = "frame-card";
  card.dataset.frameId = String(frame.id);

  const media = document.createElement("div");
  media.className = "frame-media";
  if (frame.image_width && frame.image_height) {
    media.style.aspectRatio = `${frame.image_width} / ${frame.image_height}`;
  }
  if (frame.image_available !== false) {
    const open = document.createElement("button");
    open.className = "frame-media-button";
    open.type = "button";
    open.setAttribute("aria-label", `${t("Open full-resolution stored frame")} ${frame.id}`);
    const image = document.createElement("img");
    image.src = frame.image_url || `/api/v1/dashboard/frames/${frame.id}/image`;
    image.alt = `${t("Captured frame")} ${frame.id}`;
    image.loading = "lazy";
    image.addEventListener("error", () => media.replaceChildren(missingImage()));
    open.addEventListener("click", () => openFrameViewer(frame, open));
    open.append(image);
    media.append(open);
  } else {
    media.append(missingImage(t("The database record exists, but its image file is missing.")));
  }

  const body = document.createElement("div");
  body.className = "frame-body";
  const heading = document.createElement("div");
  heading.className = "frame-title";
  const title = document.createElement("h3");
  title.textContent = `${t("Frame")} ${frame.id}`;
  const status = document.createElement("span");
  status.className = "badge";
  status.textContent = frame.processing_status ? t(frame.processing_status) : t("processed");
  heading.append(title, status);

  const time = document.createElement("p");
  time.className = "frame-time";
  time.textContent = formatTimestamp(frame.timestamp);
  time.title = frame.timestamp || "";

  const tags = document.createElement("ul");
  tags.className = "tag-list";
  const labels = (frame.objects || "").split(",").map((value) => value.trim()).filter(Boolean);
  if (labels.length === 0) {
    const tag = document.createElement("li");
    tag.className = "tag";
    tag.textContent = t("No detected objects");
    tags.append(tag);
  } else {
    labels.forEach((label) => {
      const tag = document.createElement("li");
      tag.className = "tag";
      tag.textContent = label;
      tags.append(tag);
    });
  }

  const ocr = document.createElement("p");
  ocr.className = "ocr-text";
  ocr.textContent = frame.recognized_text ? `${t("Visible text:")} ${frame.recognized_text}` : t("No OCR text recognized.");
  const quality = document.createElement("p");
  quality.className = "frame-quality";
  quality.textContent = frame.image_width && frame.image_height
    ? `${frame.image_width} × ${frame.image_height} · ${formatBytes(frame.file_size)} JPEG`
    : formatBytes(frame.file_size);
  body.append(heading, time, tags, ocr, quality);
  if (privacyState.unlocked) {
    const remove = document.createElement("button");
    remove.className = "button button-danger frame-delete";
    remove.type = "button";
    remove.textContent = t("Delete this observation");
    remove.addEventListener("click", () => deleteSingleObservation(frame.id));
    body.append(remove);
  }
  card.append(media, body);
  return card;
}

async function loadOverview() {
  const refresh = byId("refresh-overview");
  refresh.disabled = true;
  try {
    const data = await requestJson("/api/v1/dashboard/overview");
    byId("metric-frames").textContent = data.total_frames.toLocaleString();
    byId("metric-objects").textContent = data.total_detections.toLocaleString();
    byId("metric-object-types").textContent = `${data.distinct_objects.toLocaleString(dashboardLocale())} ${t("distinct object labels")}`;
    byId("metric-recent").textContent = data.recent_captures.toLocaleString();
    byId("metric-latest").textContent = data.latest_capture ? `${t("Latest:")} ${formatTimestamp(data.latest_capture)}` : t("No captures yet");
    byId("metric-database").textContent = data.database_status === "available" ? t("Healthy") : t("Unavailable");
    const aiLabels = { available: "Ready", model_missing: "Model missing", unavailable: "Unavailable" };
    byId("metric-ai").textContent = t(aiLabels[data.ai_service.status] || "Unknown");
    byId("metric-ai-model").textContent = `${data.ai_service.provider} · ${data.ai_service.model}`;
  } catch (error) {
    byId("backend-status").replaceChildren();
    const dot = document.createElement("span");
    dot.className = "status-dot";
    dot.setAttribute("aria-hidden", "true");
    byId("backend-status").append(dot, document.createTextNode(t("Dashboard API unavailable")));
    byId("backend-status").classList.add("badge-danger");
  } finally {
    refresh.disabled = false;
  }
}

async function loadTimeline(reset = false) {
  if (state.loading) return;
  state.loading = true;
  const status = byId("timeline-status");
  const loadMore = byId("load-more");
  loadMore.disabled = true;
  const requestedOffset = reset ? 0 : state.offset;
  setStatus(status, "Loading captures…");
  try {
    const page = await requestJson(`/api/v1/dashboard/frames?limit=${state.limit}&offset=${requestedOffset}`);
    const replacement = document.createDocumentFragment();
    page.items.forEach((frame) => replacement.append(frameCard(frame)));
    if (reset) {
      state.latestFrameId = page.items.length > 0 ? page.items[0].id : null;
      window.NoryaViewport.preserve(() => {
        byId("timeline-grid").replaceChildren(replacement);
      });
    } else {
      byId("timeline-grid").append(replacement);
    }
    state.offset = requestedOffset + page.items.length;
    loadMore.hidden = !page.has_more;
    setStatus(status, page.total === 0
      ? t("No processed frames are stored yet.")
      : localized(
        `Showing ${state.offset} of ${page.total} captures.`,
        `${state.offset} captures affichées sur ${page.total}.`,
        `يتم عرض ${state.offset} من أصل ${page.total} لقطة.`,
      ));
  } catch (error) {
    setStatus(status, error.message, true);
  } finally {
    state.loading = false;
    loadMore.disabled = false;
  }
}

async function searchFrames(event) {
  event.preventDefault();
  const query = byId("search-input").value.trim();
  if (!query) return;
  const status = byId("search-status");
  const results = byId("search-results");
  results.replaceChildren();
  setStatus(status, localized(`Searching for “${query}”…`, `Recherche de « ${query} »…`, `جارٍ البحث عن «${query}»…`));
  try {
    const frames = await requestJson(`/search?q=${encodeURIComponent(query)}`);
    frames.forEach((frame) => results.append(frameCard({ ...frame, image_available: true })));
    setStatus(status, frames.length === 0
      ? t("No keyword matches found.")
      : localized(
        `${frames.length} matching capture${frames.length === 1 ? "" : "s"}.`,
        `${frames.length} capture${frames.length === 1 ? " correspondante" : "s correspondantes"}.`,
        `${frames.length} ${frames.length === 1 ? "لقطة مطابقة" : "لقطات مطابقة"}.`,
      ));
  } catch (error) {
    setStatus(status, error.message, true);
  }
}

function evidenceItem(item) {
  const row = document.createElement("div");
  row.className = "evidence-item";
  const imageUrl = `/api/v1/dashboard/frames/${item.frame_id}/image`;
  const capturedAt = item.timestamp || item.captured_at;
  const viewerFrame = registerFrame({
    id: item.frame_id,
    timestamp: capturedAt,
    image_url: imageUrl,
    image_available: true,
  });
  const imageButton = document.createElement("button");
  imageButton.className = "evidence-image-button";
  imageButton.type = "button";
  imageButton.setAttribute("aria-label", `Open full-resolution evidence frame ${item.frame_id}`);
  const image = document.createElement("img");
  image.src = imageUrl;
  image.alt = `Evidence frame ${item.frame_id}`;
  image.loading = "lazy";
  const text = document.createElement("div");
  const title = document.createElement("strong");
  title.textContent = `${t("Frame")} ${item.frame_id}`;
  const detail = document.createElement("span");
  const details = [];
  if (capturedAt) details.push(formatTimestamp(capturedAt));
  if (Number.isFinite(Number(item.similarity))) {
    details.push(`${t("similarity")} ${Number(item.similarity).toFixed(3)}`);
  }
  detail.textContent = details.join(" · ") || t("Stored visual evidence");
  image.addEventListener("error", () => {
    imageButton.replaceWith(missingImage(t("Evidence image unavailable")));
    detail.textContent = `${details.join(" · ")}${details.length ? " · " : ""}${t("image unavailable")}`;
  });
  imageButton.addEventListener("click", () => openFrameViewer(viewerFrame, imageButton));
  imageButton.append(image);
  text.append(title, detail);
  row.append(imageButton, text);
  return row;
}

function showAnswerState(mode, title = "", message = "") {
  const stateView = byId("answer-state");
  const content = byId("answer-content");
  const showingAnswer = mode === "ready";

  stateView.hidden = showingAnswer;
  content.hidden = !showingAnswer;

  if (!showingAnswer) {
    byId("answer-state-title").textContent = t(title);
    byId("answer-state-message").textContent = t(message);
    stateView.setAttribute("role", mode === "error" ? "alert" : "status");
  }
}

async function askNorya(event) {
  event.preventDefault();
  if (state.asking) return;

  const question = byId("ask-question").value.trim();
  if (!question) return;
  const language = byId("ask-language").value;
  const panel = byId("answer-panel");
  const submit = byId("ask-submit");
  state.asking = true;
  panel.setAttribute("aria-busy", "true");
  submit.disabled = true;
  submit.textContent = t("Preparing answer…");
  showAnswerState(
    "loading",
    "Retrieving visual evidence…",
    "NORYA is reviewing the most relevant stored observations.",
  );
  try {
    const response = await requestJson("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, language }),
    });
    byId("answer-text").textContent = response.answer;
    byId("answer-text").dir = response.language === "ar" ? "rtl" : "ltr";
    const badge = byId("answer-confidence");
    badge.textContent = t(response.uncertain ? "Evidence uncertain" : "Grounded");
    badge.classList.toggle("badge-warning", response.uncertain);
    const evidence = byId("answer-evidence");
    evidence.replaceChildren();
    if (response.evidence.length === 0) {
      const empty = document.createElement("p");
      empty.textContent = t("No supporting frames were returned.");
      evidence.append(empty);
    } else {
      response.evidence.forEach((item) => evidence.append(evidenceItem(item)));
    }
    showAnswerState("ready");
    if (privacyState.unlocked) loadQuestionHistory(true);
  } catch (error) {
    showAnswerState("error", "NORYA could not answer", providerErrorMessage(error));
  } finally {
    state.asking = false;
    panel.setAttribute("aria-busy", "false");
    submit.disabled = false;
    submit.textContent = t("Ask NORYA");
  }
}

function questionTypeLabel(value) {
  return t(value === "live" ? "Live" : "Historical");
}

function languageLabel(value) {
  return t({ en: "English", fr: "French", ar: "Arabic" }[value] || value);
}

function qaHistoryCard(entry) {
  const card = document.createElement("article");
  card.className = "qa-history-card";

  const heading = document.createElement("div");
  heading.className = "qa-history-heading";
  const timeBlock = document.createElement("div");
  const time = document.createElement("p");
  time.textContent = formatTimestamp(entry.asked_at);
  time.title = entry.asked_at;
  timeBlock.append(time);

  const badges = document.createElement("div");
  badges.className = "qa-history-badges";
  [questionTypeLabel(entry.question_type), languageLabel(entry.language)].forEach((label) => {
    const badge = document.createElement("span");
    badge.className = "badge";
    badge.textContent = label;
    badges.append(badge);
  });
  if (entry.uncertain) {
    const uncertain = document.createElement("span");
    uncertain.className = "badge badge-warning";
    uncertain.textContent = t("Uncertain");
    badges.append(uncertain);
  }
  heading.append(timeBlock, badges);

  const question = document.createElement("p");
  question.className = "qa-history-question";
  question.textContent = entry.question;
  question.dir = entry.language === "ar" ? "rtl" : "ltr";
  const answer = document.createElement("p");
  answer.className = "qa-history-answer";
  answer.textContent = entry.answer;
  answer.dir = entry.language === "ar" ? "rtl" : "ltr";

  const evidence = document.createElement("div");
  evidence.className = "qa-history-evidence evidence-list";
  const storedEvidence = (entry.evidence || []).filter(
    (item) => item.frame_id !== null && item.frame_id !== undefined,
  );
  if (storedEvidence.length) {
    storedEvidence.forEach((item) => evidence.append(evidenceItem(item)));
  } else {
    evidence.textContent = t("No stored frame reference was recorded.");
  }

  const remove = document.createElement("button");
  remove.className = "button button-danger qa-history-delete";
  remove.type = "button";
  remove.textContent = t("Delete this Q&A entry");
  remove.addEventListener("click", () => deleteQuestionHistoryEntry(entry.id));
  card.append(heading, question, answer, evidence, remove);
  return card;
}

function updateQuestionHistoryPagination() {
  const pageCount = qaHistoryState.total === 0
    ? 0
    : Math.ceil(qaHistoryState.total / qaHistoryState.limit);
  const currentPage = pageCount === 0
    ? 0
    : Math.floor(qaHistoryState.offset / qaHistoryState.limit) + 1;
  byId("qa-history-page").textContent = pageCount === 0
    ? t("No stored Q&A")
    : localized(
      `Page ${currentPage} of ${pageCount} · ${qaHistoryState.total} total`,
      `Page ${currentPage} sur ${pageCount} · ${qaHistoryState.total} au total`,
      `الصفحة ${currentPage} من ${pageCount} · المجموع ${qaHistoryState.total}`,
    );
  byId("qa-history-previous").disabled = !privacyState.unlocked || qaHistoryState.loading || qaHistoryState.offset === 0;
  byId("qa-history-next").disabled = !privacyState.unlocked || qaHistoryState.loading || qaHistoryState.offset + qaHistoryState.limit >= qaHistoryState.total;
}

async function loadQuestionHistory(reset = false) {
  if (!privacyState.unlocked || qaHistoryState.loading) return;
  if (reset) qaHistoryState.offset = 0;
  qaHistoryState.loading = true;
  updateQuestionHistoryPagination();
  setStatus(byId("qa-history-status"), "Loading protected Q&A history…");
  try {
    const page = await requestJson(`/api/v1/dashboard/qa-history?limit=${qaHistoryState.limit}&offset=${qaHistoryState.offset}`);
    qaHistoryState.total = page.total;
    const list = byId("qa-history-list");
    list.replaceChildren();
    page.items.forEach((entry) => list.append(qaHistoryCard(entry)));
    setStatus(
      byId("qa-history-status"),
      page.total === 0
        ? "No Q&A records are stored. Separate consent may be disabled."
        : localized(
          `Showing ${page.items.length} protected Q&A record${page.items.length === 1 ? "" : "s"}.`,
          `${page.items.length} enregistrement${page.items.length === 1 ? " protégé affiché" : "s protégés affichés"}.`,
          `يتم عرض ${page.items.length} ${page.items.length === 1 ? "سجل محمي" : "سجلات محمية"}.`,
        ),
    );
  } catch (error) {
    setStatus(byId("qa-history-status"), error.message, true);
  } finally {
    qaHistoryState.loading = false;
    updateQuestionHistoryPagination();
  }
}

async function deleteQuestionHistoryEntry(entryId) {
  if (!window.confirm("Permanently delete this question and answer record?")) return;
  try {
    await requestJson(`/api/v1/privacy/qa-history/${entryId}/delete`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ confirm: true }),
    });
    if (qaHistoryState.offset > 0 && qaHistoryState.offset >= qaHistoryState.total - 1) {
      qaHistoryState.offset = Math.max(0, qaHistoryState.offset - qaHistoryState.limit);
    }
    await loadQuestionHistory(false);
  } catch (error) {
    setStatus(byId("qa-history-status"), error.message, true);
  }
}

function frameDisplaySignature(frame) {
  return JSON.stringify([
    frame.id,
    frame.timestamp,
    frame.processing_status,
    frame.image_available,
    frame.image_width,
    frame.image_height,
    frame.file_size,
    frame.objects,
    frame.recognized_text,
    privacyState.unlocked,
    dashboardLocale(),
  ]);
}

async function loadLatestFrame() {
  const status = byId("latest-status");
  try {
    const page = await requestJson("/api/v1/dashboard/frames?limit=1&offset=0");
    if (page.items.length === 0) {
      byId("latest-frame").replaceChildren();
      state.latestFrameSignature = null;
      setStatus(status, "No processed camera frame is available.");
      return null;
    }
    const frame = page.items[0];
    const signature = frameDisplaySignature(frame);
    const container = byId("latest-frame");
    if (signature !== state.latestFrameSignature || !container.firstElementChild) {
      window.NoryaViewport.preserve(() => {
        container.replaceChildren(frameCard(frame));
        state.latestFrameSignature = signature;
      });
    }
    setStatus(status, localized(
      `Latest stored observation: ${formatTimestamp(frame.timestamp)}.`,
      `Dernière observation enregistrée : ${formatTimestamp(frame.timestamp)}.`,
      `أحدث مشاهدة محفوظة: ${formatTimestamp(frame.timestamp)}.`,
    ));
    return frame.id;
  } catch (error) {
    setStatus(status, error.message, true);
    return null;
  }
}

async function refreshLatestFrameAndTimeline() {
  if (!dashboardRequestsAllowed() || document.visibilityState !== "visible") return;
  const previousLatestId = state.latestFrameId;
  const latestId = await loadLatestFrame();
  if (latestId === null || latestId === previousLatestId) return;
  if (state.loading) return;
  await Promise.all([loadOverview(), loadTimeline(true)]);
}

function setLiveMonitorState(mode, message) {
  const status = byId("live-state");
  const videoShell = byId("live-video-shell");
  const videoMessage = byId("live-video-message");
  const fallback = byId("stored-frame-fallback");
  const showingVideo = mode === "connecting" || mode === "live";

  window.NoryaViewport.preserve(() => {
    status.dataset.state = mode;
    status.dataset.messageSource = message;
    byId("live-state-text").textContent = t(message);
    byId("live-indicator").hidden = mode !== "live";
    videoShell.hidden = !showingVideo;
    videoMessage.hidden = mode === "live";
    fallback.hidden = showingVideo;
  }, { keepVisible: byId("live-monitor") });
}

function setMediaReadiness(source) {
  const readiness = byId("media-readiness");
  let state = "offline";
  let title = "Camera offline";
  let detail = "Waiting for an authorized iPhone producer.";

  if (source?.transport_connected && source?.video_track_received && source?.media_flowing && source?.available) {
    state = "ready";
    title = "Live camera ready";
    detail = "A recent decoded video frame is available to the dashboard.";
  } else if (source?.transport_connected && source?.video_track_received && source?.media_flowing) {
    state = "flowing";
    title = "Video is arriving";
    detail = "Encoded media is flowing; waiting for the first decoded frame.";
  } else if (source?.transport_connected && source?.video_track_received) {
    state = "signaling";
    title = "Video track connected";
    detail = "The track is negotiated, but media is not flowing yet.";
  } else if (source?.transport_connected) {
    state = "signaling";
    title = "Transport connected";
    detail = "The secure session is connected; waiting for a video track.";
  } else if (source?.session_id) {
    state = "signaling";
    title = "Camera session starting";
    detail = "Signaling is active; waiting for the secure transport.";
  }

  readiness.dataset.state = state;
  byId("media-readiness-title").textContent = t(title);
  byId("media-readiness-detail").textContent = t(detail);
  byId("live-transport-diagnostics").textContent = source?.transport_connected
    ? t("Connected")
    : t(source?.session_id ? "Negotiating" : "Waiting for signaling");
  byId("live-track-diagnostics").textContent = source?.video_track_received
    ? t("Video track received")
    : t("Waiting for track");
  byId("live-flow-diagnostics").textContent = source?.media_flowing
    ? t(source?.available ? "Decoded frames are fresh" : "Encoded media is flowing")
    : t("Waiting for media");
}

function notifyViewerClosed(sessionId, viewerId) {
  if (!sessionId || !viewerId) return;
  secureFetch(
    `/api/v1/dashboard/live/sessions/${sessionId}/viewers/${viewerId}`,
    { method: "DELETE", keepalive: true, skipAuthenticationRecovery: true },
  ).catch(() => {});
}

function closeLiveViewer({ notify = true } = {}) {
  const sessionId = liveViewer.sessionId;
  const viewerId = liveViewer.viewerId;
  const peer = liveViewer.peer;
  const video = byId("live-video");

  liveViewer.generation += 1;
  liveViewer.peer = null;
  liveViewer.sessionId = null;
  liveViewer.viewerId = null;
  liveViewer.connecting = false;
  liveViewer.lastVideoFrameAt = 0;
  liveViewer.statsChecking = false;
  liveViewer.browserStatsSample = null;
  liveViewer.serverSource = null;
  cancelLiveViewerRecovery();
  if (liveViewer.frameTimeout) {
    window.clearTimeout(liveViewer.frameTimeout);
    liveViewer.frameTimeout = null;
  }

  video.ontimeupdate = null;
  if (video.srcObject) {
    video.srcObject.getTracks().forEach((track) => track.stop());
    video.srcObject = null;
  }
  if (peer) {
    peer.ontrack = null;
    peer.onconnectionstatechange = null;
    peer.close();
  }
  if (notify) notifyViewerClosed(sessionId, viewerId);
}

function cancelLiveViewerRecovery() {
  if (!liveViewer.recoveryTimer) return;
  window.clearTimeout(liveViewer.recoveryTimer);
  liveViewer.recoveryTimer = null;
}

function beginLiveViewerRecovery(generation, message = "Reconnecting to the iPhone camera…") {
  if (generation !== liveViewer.generation || liveViewer.recoveryTimer) return;
  setLiveMonitorState("connecting", message);
  liveViewer.recoveryTimer = window.setTimeout(() => {
    if (generation !== liveViewer.generation) return;
    liveViewer.recoveryTimer = null;
    closeLiveViewer();
    liveViewer.retryAfter = Date.now() + 5000;
    setLiveMonitorState("error", "The live video connection could not recover.");
    loadLatestFrame();
  }, DASHBOARD_VIEWER_RECOVERY_MS);
}

function waitForIceGathering(peer, timeoutMilliseconds = 10000) {
  if (peer.iceGatheringState === "complete") return Promise.resolve();

  return new Promise((resolve, reject) => {
    const timeout = window.setTimeout(() => {
      peer.removeEventListener("icegatheringstatechange", checkState);
      reject(new Error("WebRTC connection setup timed out."));
    }, timeoutMilliseconds);
    const checkState = () => {
      if (peer.iceGatheringState !== "complete") return;
      window.clearTimeout(timeout);
      peer.removeEventListener("icegatheringstatechange", checkState);
      resolve();
    };
    peer.addEventListener("icegatheringstatechange", checkState);
  });
}

function sizeLiveVideoShell(video) {
  const width = video.videoWidth;
  const height = video.videoHeight;
  if (!width || !height) return;
  const shell = byId("live-video-shell");
  const heightLimitedWidth = Math.max(
    240,
    Math.floor(window.innerHeight * 0.72 * width / height),
  );
  shell.style.aspectRatio = `${width} / ${height}`;
  shell.style.maxWidth = `${Math.min(width, heightLimitedWidth, 960)}px`;
}

function recordLiveVideoFrame(video, generation) {
  if (generation !== liveViewer.generation || !liveViewer.peer) return;
  if (liveViewer.frameTimeout) {
    window.clearTimeout(liveViewer.frameTimeout);
    liveViewer.frameTimeout = null;
  }
  liveViewer.lastVideoFrameAt = Date.now();
  liveViewer.retryAfter = 0;
  cancelLiveViewerRecovery();
  sizeLiveVideoShell(video);
  setLiveMonitorState("live", "Live video from the connected iPhone camera");
}

function watchLiveVideoFrames(video, generation) {
  if (typeof video.requestVideoFrameCallback === "function") {
    const onFrame = () => {
      if (generation !== liveViewer.generation) return;
      recordLiveVideoFrame(video, generation);
      video.requestVideoFrameCallback(onFrame);
    };
    video.requestVideoFrameCallback(onFrame);
    return;
  }

  video.ontimeupdate = () => recordLiveVideoFrame(video, generation);
}

function updateProducerDiagnostics(source) {
  setMediaReadiness(source);
  if (!source || !source.session_id) {
    liveViewer.serverSource = null;
    byId("live-source-diagnostics").textContent = t("Waiting for measurements");
    byId("live-jpeg-diagnostics").textContent = t("Waiting for the 1 FPS sample");
    byId("live-persistence-diagnostics").textContent = t("Waiting for the 1 FPS sample");
    return;
  }
  liveViewer.serverSource = source;
  const captureDimensions = source.producer_capture_width && source.producer_capture_height
    ? `${source.producer_capture_width} × ${source.producer_capture_height} ${t("capture")}`
    : null;
  const encodedDimensions = source.producer_frame_width && source.producer_frame_height
    ? `${source.producer_frame_width} × ${source.producer_frame_height} ${t("encoded")}`
    : null;
  const dimensions = [captureDimensions, encodedDimensions].filter(Boolean).join(" → ")
    || (source.video_width && source.video_height
      ? `${source.video_width} × ${source.video_height}`
      : t("measuring resolution"));
  const measuredFps = Number.isFinite(source.producer_encoder_fps)
    ? source.producer_encoder_fps
    : source.received_fps;
  const fps = Number.isFinite(measuredFps)
    ? `${measuredFps.toFixed(1)} fps`
    : t("measuring FPS");
  const codec = source.producer_codec || source.video_codec || t("negotiating codec");
  const mediaBitrate = Number.isFinite(source.producer_media_bitrate_bps)
    ? source.producer_media_bitrate_bps
    : source.inbound_bitrate_bps;
  const bitrateDetail = Number.isFinite(source.producer_media_bitrate_bps)
    ? `${formatBitrate(mediaBitrate)} media`
    : `${formatBitrate(mediaBitrate)} transport`;
  const target = Number.isFinite(source.producer_target_encoder_bitrate_bps)
    ? ` · target ${formatBitrate(source.producer_target_encoder_bitrate_bps)}`
    : "";
  const bandwidth = Number.isFinite(source.producer_available_outgoing_bitrate_bps)
    ? ` · BWE ${formatBitrate(source.producer_available_outgoing_bitrate_bps)}`
    : "";
  const loss = Number.isFinite(source.producer_packet_loss_percent)
    ? source.producer_packet_loss_percent
    : null;
  const captureFps = Number.isFinite(source.producer_capture_fps)
    ? ` · ${source.producer_capture_fps.toFixed(1)} fps ${t("capture")}`
    : "";
  const cameraModes = [source.producer_camera_focus_mode, source.producer_camera_exposure_mode]
    .filter(Boolean).join(" / ");
  const encoderQuality = Number.isFinite(source.producer_encoder_average_qp)
    ? ` · QP ${source.producer_encoder_average_qp.toFixed(1)}`
    : "";
  const encoderTime = Number.isFinite(source.producer_encoder_average_encode_time_ms)
    ? ` · ${source.producer_encoder_average_encode_time_ms.toFixed(1)} ms ${t("encode")}`
    : "";
  const recoverySignals = [
    Number.isFinite(source.producer_nack_count) ? `NACK ${source.producer_nack_count}` : null,
    Number.isFinite(source.producer_pli_count) ? `PLI ${source.producer_pli_count}` : null,
  ].filter(Boolean).join(" · ");
  byId("live-source-diagnostics").textContent =
    `${dimensions} · ${fps}${captureFps} · ${bitrateDetail}${target}${bandwidth} · ${formatLoss(loss)} · ${formatRtt(source.producer_rtt_ms)} · ${codec}${encoderQuality}${encoderTime}${cameraModes ? ` · ${cameraModes}` : ""}${recoverySignals ? ` · ${recoverySignals}` : ""}`;

  const jpeg = Number.isFinite(source.latest_jpeg_bytes)
    ? `${formatBytes(source.latest_jpeg_bytes)} at quality ${source.latest_jpeg_quality || "?"}`
    : t("Waiting for the 1 FPS sample");
  const timing = Number.isFinite(source.latest_processing_ms)
    ? ` · analysis ${source.latest_processing_ms.toFixed(1)} ms`
    : "";
  const encoding = Number.isFinite(source.latest_jpeg_encode_ms)
    ? ` · JPEG ${source.latest_jpeg_encode_ms.toFixed(1)} ms`
    : "";
  byId("live-jpeg-diagnostics").textContent = `${jpeg}${encoding}${timing}`;

  const accepted = Number.isFinite(source.frames_accepted) ? source.frames_accepted : 0;
  const rejected = Number.isFinite(source.frames_rejected) ? source.frames_rejected : 0;
  const sampled = Number.isFinite(source.frames_sampled) ? source.frames_sampled : 0;
  const latestSaved = source.latest_saved_frame_id
    ? ` · saved frame ${source.latest_saved_frame_id}`
    : ` · ${t("no saved frame this session")}`;
  const persistenceLatency = Number.isFinite(source.latest_persistence_latency_ms)
    ? ` in ${source.latest_persistence_latency_ms.toFixed(0)} ms`
    : "";
  byId("live-persistence-diagnostics").textContent =
    `${sampled} ${t("sampled")} · ${accepted} ${t("accepted")} · ${rejected} ${t("rejected")} · ${source.latest_selection_reason || t("waiting for decision")}${latestSaved}${persistenceLatency}`;
}

async function updateBrowserDiagnostics() {
  const peer = liveViewer.peer;
  if (!peer || liveViewer.statsChecking) return;
  liveViewer.statsChecking = true;
  try {
    const reports = await peer.getStats();
    let inbound = null;
    reports.forEach((report) => {
      if (
        report.type === "inbound-rtp"
        && (report.kind === "video" || report.mediaType === "video")
      ) inbound = report;
    });
    if (!inbound) return;

    let candidatePair = null;
    let codec = null;
    reports.forEach((report) => {
      if (
        report.type === "candidate-pair"
        && report.state === "succeeded"
        && (report.nominated || report.selected)
      ) candidatePair = report;
      if (report.type === "codec" && report.id === inbound.codecId) codec = report;
    });

    let bitrate = null;
    const previous = liveViewer.browserStatsSample;
    if (
      previous
      && inbound.timestamp > previous.timestamp
      && inbound.bytesReceived >= previous.bytesReceived
    ) {
      bitrate = (inbound.bytesReceived - previous.bytesReceived) * 8000
        / (inbound.timestamp - previous.timestamp);
    }
    liveViewer.browserStatsSample = {
      bytesReceived: inbound.bytesReceived,
      timestamp: inbound.timestamp,
    };
    const video = byId("live-video");
    const width = inbound.frameWidth || video.videoWidth;
    const height = inbound.frameHeight || video.videoHeight;
    const dimensions = width && height ? `${width} × ${height}` : "measuring resolution";
    const fps = Number.isFinite(inbound.framesPerSecond)
      ? `${inbound.framesPerSecond.toFixed(1)} fps`
      : "measuring FPS";
    const server = liveViewer.serverSource;
    const serverBitrate = server && Number.isFinite(server.viewer_media_bitrate_bps)
      ? ` · server ${formatBitrate(server.viewer_media_bitrate_bps)}`
      : "";
    const bandwidth = candidatePair && Number.isFinite(candidatePair.availableIncomingBitrate)
      ? ` · BWE ${formatBitrate(candidatePair.availableIncomingBitrate)}`
      : "";
    const loss = Number.isFinite(inbound.packetsLost) && Number.isFinite(inbound.packetsReceived)
      ? Math.max(0, inbound.packetsLost) / Math.max(1, inbound.packetsLost + inbound.packetsReceived) * 100
      : null;
    const rttMs = candidatePair && Number.isFinite(candidatePair.currentRoundTripTime)
      ? candidatePair.currentRoundTripTime * 1000
      : server?.viewer_rtt_ms;
    const codecName = codec?.mimeType || server?.viewer_codec || "codec unknown";
    byId("live-browser-diagnostics").textContent =
      `${dimensions} · ${fps} · ${formatBitrate(bitrate)} media${serverBitrate}${bandwidth} · ${formatLoss(loss)} · ${formatRtt(rttMs)} · ${codecName}`;
  } catch (_) {
    byId("live-browser-diagnostics").textContent = "Browser WebRTC statistics unavailable";
  } finally {
    liveViewer.statsChecking = false;
  }
}

async function startLiveViewer(sessionId) {
  if (liveViewer.connecting) return;
  if (
    liveViewer.sessionId === sessionId
    && liveViewer.peer
    && ["new", "connecting", "connected"].includes(
      liveViewer.peer.connectionState,
    )
  ) return;

  closeLiveViewer();
  liveViewer.connecting = true;
  liveViewer.sessionId = sessionId;
  const generation = liveViewer.generation;
  setLiveMonitorState("connecting", "Connecting to the iPhone camera…");

  const peer = new RTCPeerConnection({ iceServers: [] });
  liveViewer.peer = peer;
  const video = byId("live-video");

  peer.ontrack = (event) => {
    if (generation !== liveViewer.generation || event.track.kind !== "video") {
      event.track.stop();
      return;
    }
    video.srcObject = event.streams[0] || new MediaStream([event.track]);
    watchLiveVideoFrames(video, generation);
  };
  peer.onconnectionstatechange = () => {
    if (generation !== liveViewer.generation) return;
    if (peer.connectionState === "connected") {
      cancelLiveViewerRecovery();
      if (liveViewer.lastVideoFrameAt) {
        setLiveMonitorState("live", "Live video from the connected iPhone camera");
      }
      return;
    }
    if (peer.connectionState === "disconnected") {
      beginLiveViewerRecovery(generation);
      return;
    }
    if (["failed", "closed"].includes(peer.connectionState)) {
      closeLiveViewer();
      liveViewer.retryAfter = Date.now() + 5000;
      setLiveMonitorState(
        peer.connectionState === "failed" ? "error" : "disconnected",
        peer.connectionState === "failed"
          ? "The live video connection failed."
          : "The iPhone camera disconnected.",
      );
      loadLatestFrame();
    }
  };

  try {
    peer.addTransceiver("video", { direction: "recvonly" });
    const offer = await peer.createOffer();
    await peer.setLocalDescription(offer);
    await waitForIceGathering(peer);
    const answer = await requestJson(
      `/api/v1/dashboard/live/sessions/${sessionId}/viewers`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          sdp: peer.localDescription.sdp,
          type: "offer",
        }),
      },
    );

    if (generation !== liveViewer.generation) {
      notifyViewerClosed(answer.session_id, answer.viewer_id);
      return;
    }

    liveViewer.viewerId = answer.viewer_id;
    await peer.setRemoteDescription({ sdp: answer.sdp, type: answer.type });
    liveViewer.frameTimeout = window.setTimeout(() => {
      if (
        generation !== liveViewer.generation
        || liveViewer.lastVideoFrameAt
      ) return;
      closeLiveViewer();
      liveViewer.retryAfter = Date.now() + 5000;
      setLiveMonitorState("error", "Connected, but no live video frames arrived.");
      loadLatestFrame();
    }, 10000);
  } catch (error) {
    if (generation !== liveViewer.generation) return;
    closeLiveViewer();
    liveViewer.retryAfter = Date.now() + 5000;
    setLiveMonitorState("error", error.message || "Live video could not connect.");
    loadLatestFrame();
  } finally {
    if (generation === liveViewer.generation) liveViewer.connecting = false;
  }
}

async function checkLiveCamera() {
  if (!dashboardRequestsAllowed() || liveViewer.statusChecking || document.visibilityState !== "visible") return;
  liveViewer.statusChecking = true;
  try {
    const source = await requestJson("/api/v1/dashboard/live/status");
    updateProducerDiagnostics(source);
    if (source.session_id && source.transport_connected && source.video_track_received) {
      if (Date.now() < liveViewer.retryAfter) return;
      await startLiveViewer(source.session_id);
      if (!source.available && liveViewer.peer) {
        beginLiveViewerRecovery(
          liveViewer.generation,
          "Live video paused. Reconnecting to the iPhone camera…",
        );
      }
      return;
    }

    if (liveViewer.peer || liveViewer.sessionId) {
      beginLiveViewerRecovery(
        liveViewer.generation,
        "Live camera status is temporarily unavailable. Reconnecting…",
      );
      return;
    }
    liveViewer.retryAfter = 0;
    setLiveMonitorState("waiting", "Waiting for camera");
  } catch (error) {
    if (liveViewer.peer || liveViewer.sessionId) {
      beginLiveViewerRecovery(
        liveViewer.generation,
        "Live camera status is temporarily unavailable. Reconnecting…",
      );
      return;
    }
    setLiveMonitorState("error", "Live camera status is unavailable.");
  } finally {
    liveViewer.statusChecking = false;
  }
}

function monitorLiveVideoHealth() {
  if (!dashboardRequestsAllowed()) return;
  updateBrowserDiagnostics();
  if (
    liveViewer.lastVideoFrameAt
    && Date.now() - liveViewer.lastVideoFrameAt > 5000
  ) {
    beginLiveViewerRecovery(
      liveViewer.generation,
      "Live video paused. Reconnecting to the iPhone camera…",
    );
  }
}

function updateVisionProviderInterface(settings = privacyState.providerSettings) {
  const administratorEnabled = privacyState.unlocked && authenticationState.administrator;
  const localButton = byId("select-local-provider");
  const cloudButton = byId("select-cloud-provider");
  window.NoryaViewport.preserve(() => {
    const provider = settings?.provider || null;
    const consent = settings?.cloud_vision_consent === true;
    const configured = settings?.openai_configured === true;
    byId("provider-active-badge").textContent = provider === "openai"
      ? localized("Cloud AI — OpenAI active", "IA cloud — OpenAI active", "الذكاء السحابي — OpenAI مفعّل")
      : provider === "ollama"
        ? localized("Local AI — Qwen active", "IA locale — Qwen active", "الذكاء المحلي — Qwen مفعّل")
        : localized("Not loaded", "Non chargé", "غير محمّل");
    byId("provider-consent-badge").textContent = consent
      ? localized("Cloud consent enabled", "Consentement cloud activé", "الموافقة السحابية مفعّلة")
      : localized("Cloud consent disabled", "Consentement cloud désactivé", "الموافقة السحابية معطّلة");
    byId("provider-consent-badge").classList.toggle("badge-warning", !consent);
    byId("provider-configuration-badge").textContent = settings
      ? configured
        ? localized("OpenAI configured", "OpenAI configuré", "تم إعداد OpenAI")
        : localized("OpenAI not configured", "OpenAI non configuré", "لم يتم إعداد OpenAI")
      : localized("Configuration not loaded", "Configuration non chargée", "الإعداد غير محمّل");
    byId("provider-configuration-badge").classList.toggle("badge-warning", !configured);

    localButton.disabled = !administratorEnabled || privacyState.providerBusy || !settings;
    cloudButton.disabled = !administratorEnabled || privacyState.providerBusy || !configured;
    localButton.setAttribute("aria-pressed", String(provider === "ollama"));
    cloudButton.setAttribute("aria-pressed", String(provider === "openai"));
    localButton.querySelector(".provider-choice-state").textContent = provider === "ollama"
      ? localized("Selected", "Sélectionné", "محدد")
      : localized("Select", "Sélectionner", "اختيار");
    cloudButton.querySelector(".provider-choice-state").textContent = provider === "openai"
      ? localized("Selected", "Sélectionné", "محدد")
      : configured
        ? localized("Select", "Sélectionner", "اختيار")
        : localized("Not configured", "Non configuré", "غير مُعدّ");

    byId("provider-model").textContent = settings?.openai_model || "—";
    byId("provider-max-images").textContent = Number.isInteger(settings?.cloud_max_images)
      ? settings.cloud_max_images.toLocaleString(dashboardLocale())
      : "—";
    byId("provider-daily-requests").textContent = Number.isInteger(settings?.cloud_daily_request_limit)
      ? settings.cloud_daily_request_limit.toLocaleString(dashboardLocale())
      : "—";
    byId("provider-monthly-requests").textContent = Number.isInteger(settings?.cloud_monthly_request_limit)
      ? settings.cloud_monthly_request_limit.toLocaleString(dashboardLocale())
      : "—";
    byId("provider-daily-spend").textContent = formatUsdMicrousd(settings?.cloud_daily_spend_limit_microusd);
    byId("provider-monthly-spend").textContent = formatUsdMicrousd(settings?.cloud_monthly_spend_limit_microusd);
    byId("provider-configuration-help").textContent = configured
      ? localized(
        "OpenAI is configured. This status does not verify provider availability.",
        "OpenAI est configuré. Cet état ne vérifie pas la disponibilité du fournisseur.",
        "تم إعداد OpenAI. لا تتحقق هذه الحالة من توفر المزوّد.",
      )
      : localized(
        "OpenAI is not configured. Local Qwen remains available without cloud processing.",
        "OpenAI n’est pas configuré. Qwen local reste disponible sans traitement cloud.",
        "لم يتم إعداد OpenAI. يبقى Qwen المحلي متاحًا من دون معالجة سحابية.",
      );
  }, { keepVisible: byId("live-monitor") });
}

async function loadVisionProviderSettings() {
  if (!privacyState.unlocked || !authenticationState.administrator || privacyState.providerBusy) return;
  privacyState.providerBusy = true;
  updateVisionProviderInterface();
  setStatus(byId("provider-status"), localized(
    "Loading provider settings…",
    "Chargement des réglages du fournisseur…",
    "جارٍ تحميل إعدادات المزوّد…",
  ));
  try {
    const settings = await requestJson("/api/v1/vision-provider");
    privacyState.providerSettings = settings;
    updateVisionProviderInterface(settings);
    setStatus(byId("provider-status"), localized(
      "Visual AI provider settings loaded.",
      "Les réglages du fournisseur d’IA visuelle sont chargés.",
      "تم تحميل إعدادات مزوّد الذكاء الاصطناعي البصري.",
    ));
  } catch (error) {
    setStatus(byId("provider-status"), providerErrorMessage(error), true);
  } finally {
    privacyState.providerBusy = false;
    updateVisionProviderInterface();
  }
}

async function updateVisionProvider(provider, cloudConsent) {
  if (!privacyState.unlocked || !authenticationState.administrator || privacyState.providerBusy) return;
  privacyState.providerBusy = true;
  updateVisionProviderInterface();
  setStatus(byId("provider-status"), localized(
    "Updating the Visual AI provider…",
    "Mise à jour du fournisseur d’IA visuelle…",
    "جارٍ تحديث مزوّد الذكاء الاصطناعي البصري…",
  ));
  try {
    const settings = await requestJson("/api/v1/vision-provider", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ provider, cloud_vision_consent: cloudConsent }),
    });
    privacyState.providerSettings = settings;
    updateVisionProviderInterface(settings);
    setStatus(byId("provider-status"), provider === "ollama"
      ? localized(
        "Local Qwen is active and cloud consent is disabled.",
        "Qwen local est actif et le consentement cloud est désactivé.",
        "Qwen المحلي مفعّل والموافقة السحابية معطّلة.",
      )
      : localized(
        "OpenAI is active with explicit cloud consent.",
        "OpenAI est actif avec un consentement cloud explicite.",
        "OpenAI مفعّل مع موافقة سحابية صريحة.",
      ));
  } catch (error) {
    setStatus(byId("provider-status"), providerErrorMessage(error), true);
  } finally {
    privacyState.providerBusy = false;
    updateVisionProviderInterface();
  }
}

function openProviderConsentDialog() {
  const settings = privacyState.providerSettings;
  if (!settings?.openai_configured) {
    setStatus(byId("provider-status"), providerErrorMessage(new DashboardRequestError(
      "OpenAI is not configured on this backend.",
      409,
    )), true);
    return;
  }
  const dialog = byId("provider-consent-dialog");
  byId("provider-cloud-disclosure").textContent = t(settings.cloud_processing_disclosure);
  byId("provider-cloud-consent").checked = false;
  byId("provider-consent-confirm").disabled = true;
  dialog.showModal();
  byId("provider-cloud-consent").focus();
}

function closeProviderConsentDialog() {
  const dialog = byId("provider-consent-dialog");
  if (dialog.open) dialog.close();
  byId("provider-cloud-consent").checked = false;
  byId("provider-consent-confirm").disabled = true;
  if (!byId("select-cloud-provider").disabled) byId("select-cloud-provider").focus();
}

async function loadPrivacyStatus() {
  try {
    const data = await requestJson("/api/v1/privacy");
    byId("visual-memory-consent").checked = data.visual_memory_consent;
    byId("face-blurring-enabled").checked = data.face_blurring_enabled !== false;
    byId("retention-days").value = data.retention_days === null ? "keep" : String(data.retention_days);
    byId("qa-history-consent").checked = data.qa_history_consent === true;
    byId("qa-history-retention-days").value = data.qa_history_retention_days === null ? "keep" : String(data.qa_history_retention_days);
    if (!data.administration_enabled) {
      setStatus(byId("privacy-status"), "Privacy administration is disabled on the server.", true);
    } else if (authenticationState.administrator) {
      setStatus(byId("privacy-status"), "Administrator session active until the browser session expires.");
    } else {
      setStatus(byId("privacy-status"), "Enter a one-time administrator code to manage private data.");
    }
  } catch (error) {
    setStatus(byId("privacy-status"), error.message, true);
  }
}

function setPrivacyControls(enabled) {
  const administratorEnabled = enabled && authenticationState.administrator;
  ["visual-memory-consent", "face-blurring-enabled", "retention-days", "qa-history-consent", "qa-history-retention-days", "save-privacy", "preview-retention", "preview-qa-retention", "delete-all-history", "delete-all-qa-history", "create-backup", "restore-file", "refresh-qa-history"].forEach((id) => {
    byId(id).disabled = !administratorEnabled;
  });
  byId("apply-retention").disabled = !administratorEnabled || privacyState.retentionPreview === null;
  byId("apply-qa-retention").disabled = !administratorEnabled || privacyState.qaRetentionPreview === null;
  byId("validate-backup").disabled = !administratorEnabled || privacyState.restoreFile === null;
  byId("restore-backup").disabled = !administratorEnabled || !privacyState.restoreValidated;
  updateVisionProviderInterface();
  updateQuestionHistoryPagination();
}

async function unlockPrivacy() {
  if (window.location.protocol !== "https:") {
    byId("administrator-code").value = "";
    setStatus(byId("privacy-status"), "Administrator access is allowed only through the trusted HTTPS dashboard.", true);
    return;
  }
  if (!authenticationState.authenticated) {
    setStatus(byId("privacy-status"), "Pair this browser before requesting administrator access.", true);
    openPairingDialog("Pair this browser before requesting administrator access.");
    return;
  }
  const code = byId("administrator-code").value.trim();
  if (!/^[0-9]{8}$/.test(code)) {
    setStatus(byId("privacy-status"), "Enter the complete eight-digit administrator code.", true);
    byId("administrator-code").focus();
    return;
  }
  try {
    const session = await requestJson("/api/v1/dashboard/auth/administrator", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pairing_code: code }),
    });
    applyAuthenticatedSession(session);
    privacyState.unlocked = true;
    setPrivacyControls(true);
    byId("administrator-code").value = "";
    setStatus(byId("privacy-status"), "Administrator session active until the browser session expires.");
    await Promise.all([
      loadTimeline(true),
      loadQuestionHistory(true),
      loadVisionProviderSettings(),
    ]);
  } catch (error) {
    setStatus(byId("privacy-status"), error.message, true);
  }
}

async function savePrivacyPreferences() {
  const retention = byId("retention-days").value;
  const qaRetention = byId("qa-history-retention-days").value;
  try {
    const data = await requestJson("/api/v1/privacy", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        visual_memory_consent: byId("visual-memory-consent").checked,
        face_blurring_enabled: byId("face-blurring-enabled").checked,
        retention_days: retention === "keep" ? null : Number(retention),
        qa_history_consent: byId("qa-history-consent").checked,
        qa_history_retention_days: qaRetention === "keep" ? null : Number(qaRetention),
      }),
    });
    setStatus(byId("privacy-status"), `Visual memory: ${data.visual_memory_consent ? "enabled" : "disabled"}. Face blurring: ${data.face_blurring_enabled ? "enabled" : "disabled"}. Q&A history: ${data.qa_history_consent ? "enabled" : "disabled"}.`);
  } catch (error) {
    setStatus(byId("privacy-status"), error.message, true);
  }
}

async function previewQuestionAnswerRetention() {
  const value = byId("qa-history-retention-days").value;
  if (value === "keep") {
    privacyState.qaRetentionPreview = null;
    byId("apply-qa-retention").disabled = true;
    setStatus(byId("qa-deletion-status"), "Choose 7, 30, or 90 days to preview expired Q&A records.", true);
    return;
  }
  try {
    const preview = await requestJson("/api/v1/privacy/qa-history/retention/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ retention_days: Number(value) }),
    });
    privacyState.qaRetentionPreview = preview;
    byId("apply-qa-retention").disabled = preview.count === 0;
    setStatus(byId("qa-deletion-status"), `${preview.count} Q&A record${preview.count === 1 ? "" : "s"} would be deleted.`);
  } catch (error) {
    setStatus(byId("qa-deletion-status"), error.message, true);
  }
}

async function applyQuestionAnswerRetention() {
  const preview = privacyState.qaRetentionPreview;
  if (!preview || !window.confirm(`Permanently delete ${preview.count} previewed Q&A records?`)) return;
  try {
    const result = await requestJson("/api/v1/privacy/qa-history/retention/apply", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ retention_days: preview.retention_days, confirm: true, expected_count: preview.count }),
    });
    privacyState.qaRetentionPreview = null;
    setPrivacyControls(true);
    setStatus(byId("qa-deletion-status"), `${result.deleted} Q&A records were deleted.`);
    await loadQuestionHistory(true);
  } catch (error) {
    setStatus(byId("qa-deletion-status"), error.message, true);
  }
}

async function deleteAllQuestionAnswerHistory() {
  try {
    const preview = await requestJson("/api/v1/privacy/qa-history/preview");
    setStatus(byId("qa-deletion-status"), `${preview.count} Q&A records are currently stored.`);
    if (preview.count === 0 || !window.confirm(`Permanently delete all ${preview.count} Q&A records? This cannot be undone.`)) return;
    const result = await requestJson("/api/v1/privacy/qa-history/delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ confirm: true, expected_count: preview.count }),
    });
    setStatus(byId("qa-deletion-status"), `${result.deleted} Q&A records were deleted.`);
    await loadQuestionHistory(true);
  } catch (error) {
    setStatus(byId("qa-deletion-status"), error.message, true);
  }
}

async function previewRetention() {
  const value = byId("retention-days").value;
  if (value === "keep") {
    privacyState.retentionPreview = null;
    byId("apply-retention").disabled = true;
    setStatus(byId("deletion-status"), "Choose 7, 30, or 90 days to preview expired observations.", true);
    return;
  }
  try {
    const preview = await requestJson("/api/v1/privacy/retention/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ retention_days: Number(value) }),
    });
    privacyState.retentionPreview = preview;
    byId("apply-retention").disabled = preview.count === 0;
    setStatus(byId("deletion-status"), `${preview.count} observation${preview.count === 1 ? "" : "s"} would be deleted. ${preview.missing_images.length} referenced image${preview.missing_images.length === 1 ? " is" : "s are"} already missing.`);
  } catch (error) {
    setStatus(byId("deletion-status"), error.message, true);
  }
}

async function applyRetention() {
  const preview = privacyState.retentionPreview;
  if (!preview || !window.confirm(`Permanently delete ${preview.count} previewed observations?`)) return;
  try {
    const result = await requestJson("/api/v1/privacy/retention/apply", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ retention_days: preview.retention_days, confirm: true, expected_count: preview.count }),
    });
    privacyState.retentionPreview = null;
    setPrivacyControls(true);
    setStatus(byId("deletion-status"), `${result.deleted} observations were deleted.`);
    await Promise.all([loadOverview(), loadTimeline(true), loadLatestFrame()]);
  } catch (error) {
    setStatus(byId("deletion-status"), error.message, true);
  }
}

async function deleteAllHistory() {
  try {
    const preview = await requestJson("/api/v1/privacy/history/preview");
    setStatus(byId("deletion-status"), `${preview.count} observations are currently stored.`);
    if (preview.count === 0 || !window.confirm(`Permanently delete all ${preview.count} visual-memory observations? This cannot be undone.`)) return;
    const result = await requestJson("/api/v1/privacy/history/delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ confirm: true, expected_count: preview.count }),
    });
    setStatus(byId("deletion-status"), `${result.deleted} observations were deleted.`);
    await Promise.all([loadOverview(), loadTimeline(true), loadLatestFrame()]);
  } catch (error) {
    setStatus(byId("deletion-status"), error.message, true);
  }
}

async function deleteSingleObservation(frameId) {
  if (!window.confirm(`Permanently delete observation ${frameId}?`)) return;
  try {
    await requestJson(`/api/v1/privacy/observations/${frameId}/delete`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ confirm: true }),
    });
    const cards = Array.from(document.querySelectorAll(".frame-card"));
    const affected = cards.filter((card) => card.dataset.frameId === String(frameId));
    const timelineCard = affected.find((card) => card.closest("#timeline-grid"));
    const focusTarget = timelineCard?.nextElementSibling?.querySelector("button")
      || timelineCard?.previousElementSibling?.querySelector("button")
      || byId("timeline-title");
    window.NoryaViewport.preserve(() => {
      affected.forEach((card) => card.remove());
      frameViewerState.frames.delete(Number(frameId));
      if (timelineCard) state.offset = Math.max(0, state.offset - 1);
    });
    if (focusTarget) {
      if (focusTarget === byId("timeline-title")) focusTarget.tabIndex = -1;
      focusTarget.focus({ preventScroll: true });
    }
    setStatus(byId("deletion-status"), localized(
      `Observation ${frameId} was deleted.`,
      `L’observation ${frameId} a été supprimée.`,
      `تم حذف المشاهدة ${frameId}.`,
    ));
    const [, latestId] = await Promise.all([loadOverview(), loadLatestFrame()]);
    if (latestId !== null) state.latestFrameId = latestId;
  } catch (error) {
    setStatus(byId("deletion-status"), error.message, true);
  }
}

async function createBackup() {
  setStatus(byId("backup-status"), "Preparing a consistent backup…");
  try {
    const response = await secureFetch("/api/v1/privacy/backup", { method: "POST" });
    if (!response.ok) {
      const payload = await response.json();
      throw new Error(payload.detail || "Backup creation failed.");
    }
    const blob = await response.blob();
    const disposition = response.headers.get("content-disposition") || "";
    const match = disposition.match(/filename="?([^";]+)"?/);
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = match ? match[1] : "norya-visual-memory.zip";
    link.click();
    URL.revokeObjectURL(link.href);
    setStatus(byId("backup-status"), "Backup downloaded. Store it securely because it contains private images.");
  } catch (error) {
    setStatus(byId("backup-status"), error.message, true);
  }
}

function chooseRestoreFile() {
  privacyState.restoreFile = byId("restore-file").files[0] || null;
  privacyState.restoreValidated = false;
  setPrivacyControls(privacyState.unlocked);
  setStatus(byId("backup-status"), privacyState.restoreFile ? `Selected ${privacyState.restoreFile.name}. Validate it before restoring.` : "No backup selected.");
}

async function validateRestoreFile() {
  if (!privacyState.restoreFile) return;
  try {
    const report = await requestJson("/api/v1/privacy/backup/validate", {
      method: "POST",
      headers: { "Content-Type": "application/zip" },
      body: privacyState.restoreFile,
    });
    privacyState.restoreValidated = report.restorable;
    setPrivacyControls(true);
    setStatus(byId("backup-status"), report.restorable ? `Valid backup: ${report.frames} frames and ${report.images} images.` : `Backup cannot be restored: ${[...report.errors, ...report.missing_images].join("; ")}`, !report.restorable);
  } catch (error) {
    privacyState.restoreValidated = false;
    setPrivacyControls(true);
    setStatus(byId("backup-status"), error.message, true);
  }
}

async function restoreBackup() {
  if (!privacyState.restoreFile || !privacyState.restoreValidated || !window.confirm("Restore this validated backup? Existing records will never be overwritten; any conflict stops the restore.")) return;
  try {
    const result = await requestJson("/api/v1/privacy/restore?confirm=true", {
      method: "POST",
      headers: { "Content-Type": "application/zip" },
      body: privacyState.restoreFile,
    });
    setStatus(byId("backup-status"), `Restored ${result.restored_frames} frames and ${result.restored_images} images.`);
    privacyState.restoreValidated = false;
    setPrivacyControls(true);
    await Promise.all([loadOverview(), loadTimeline(true), loadLatestFrame()]);
  } catch (error) {
    setStatus(byId("backup-status"), error.message, true);
  }
}

byId("frame-viewer-image").addEventListener("load", (event) => {
  const image = event.currentTarget;
  const frameId = Number(image.dataset.frameId);
  if (frameId !== frameViewerState.currentId) return;
  const frame = registerFrame({
    ...(frameViewerState.frames.get(frameId) || {}),
    id: frameId,
    image_width: image.naturalWidth,
    image_height: image.naturalHeight,
  });
  byId("frame-viewer-dimensions").textContent = `${image.naturalWidth} × ${image.naturalHeight} pixels`;
  byId("frame-viewer-image-status").hidden = true;
  if (frame) updateFrameViewerNavigation();
});
byId("frame-viewer-image").addEventListener("error", () => {
  const status = byId("frame-viewer-image-status");
  status.hidden = false;
  status.textContent = "The original stored JPEG is unavailable.";
});
byId("frame-viewer-close").addEventListener("click", closeFrameViewer);
byId("frame-viewer").addEventListener("click", (event) => {
  if (event.target.hasAttribute("data-viewer-close")) closeFrameViewer();
});
byId("frame-viewer-previous").addEventListener("click", () => navigateFrameViewer(-1));
byId("frame-viewer-next").addEventListener("click", () => navigateFrameViewer(1));
byId("frame-viewer-zoom-in").addEventListener("click", () => setFrameViewerZoom(frameViewerState.scale * 1.25));
byId("frame-viewer-zoom-out").addEventListener("click", () => setFrameViewerZoom(frameViewerState.scale / 1.25));
byId("frame-viewer-reset").addEventListener("click", resetFrameViewerView);

const frameViewerCanvas = byId("frame-viewer-canvas");
frameViewerCanvas.addEventListener("wheel", (event) => {
  event.preventDefault();
  setFrameViewerZoom(frameViewerState.scale * (event.deltaY < 0 ? 1.2 : 1 / 1.2));
}, { passive: false });
frameViewerCanvas.addEventListener("dblclick", () => {
  setFrameViewerZoom(frameViewerState.scale > 1 ? 1 : 2);
});
frameViewerCanvas.addEventListener("pointerdown", (event) => {
  if (frameViewerState.scale <= 1) return;
  frameViewerState.activePointer = event.pointerId;
  frameViewerState.lastPointerX = event.clientX;
  frameViewerState.lastPointerY = event.clientY;
  frameViewerCanvas.dataset.dragging = "true";
  frameViewerCanvas.setPointerCapture(event.pointerId);
});
frameViewerCanvas.addEventListener("pointermove", (event) => {
  if (frameViewerState.activePointer !== event.pointerId) return;
  frameViewerState.offsetX += event.clientX - frameViewerState.lastPointerX;
  frameViewerState.offsetY += event.clientY - frameViewerState.lastPointerY;
  frameViewerState.lastPointerX = event.clientX;
  frameViewerState.lastPointerY = event.clientY;
  updateFrameViewerTransform();
});
function finishFrameViewerPan(event) {
  if (frameViewerState.activePointer !== event.pointerId) return;
  frameViewerState.activePointer = null;
  frameViewerCanvas.dataset.dragging = "false";
  if (frameViewerCanvas.hasPointerCapture(event.pointerId)) {
    frameViewerCanvas.releasePointerCapture(event.pointerId);
  }
}
frameViewerCanvas.addEventListener("pointerup", finishFrameViewerPan);
frameViewerCanvas.addEventListener("pointercancel", finishFrameViewerPan);

document.addEventListener("keydown", (event) => {
  const authGate = byId("auth-gate");
  if (!authGate.hidden) {
    if (event.key === "Escape" && !authenticationState.required) {
      event.preventDefault();
      closePairingDialog();
      byId("auth-open").focus();
      return;
    }
    if (event.key === "Tab") {
      const focusable = Array.from(
        authGate.querySelectorAll("button:not(:disabled):not([hidden]), input:not(:disabled)"),
      );
      if (focusable.length === 0) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
    return;
  }
  const viewer = byId("frame-viewer");
  if (viewer.hidden) return;
  if (event.key === "Escape") {
    event.preventDefault();
    closeFrameViewer();
  } else if (event.key === "ArrowLeft") {
    event.preventDefault();
    navigateFrameViewer(-1);
  } else if (event.key === "ArrowRight") {
    event.preventDefault();
    navigateFrameViewer(1);
  } else if (event.key === "+" || event.key === "=") {
    event.preventDefault();
    setFrameViewerZoom(frameViewerState.scale * 1.25);
  } else if (event.key === "-") {
    event.preventDefault();
    setFrameViewerZoom(frameViewerState.scale / 1.25);
  } else if (event.key === "0") {
    event.preventDefault();
    resetFrameViewerView();
  } else if (event.key === "Tab") {
    const focusable = Array.from(
      viewer.querySelectorAll("button:not(:disabled), [tabindex='0']"),
    ).filter((element) => !element.hidden);
    if (focusable.length === 0) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }
});

byId("refresh-overview").addEventListener("click", loadOverview);
byId("load-more").addEventListener("click", () => loadTimeline(false));
byId("search-form").addEventListener("submit", searchFrames);
byId("ask-form").addEventListener("submit", askNorya);
byId("refresh-qa-history").addEventListener("click", () => loadQuestionHistory(false));
byId("qa-history-previous").addEventListener("click", () => {
  qaHistoryState.offset = Math.max(0, qaHistoryState.offset - qaHistoryState.limit);
  loadQuestionHistory(false);
});
byId("qa-history-next").addEventListener("click", () => {
  if (qaHistoryState.offset + qaHistoryState.limit < qaHistoryState.total) {
    qaHistoryState.offset += qaHistoryState.limit;
    loadQuestionHistory(false);
  }
});
byId("privacy-unlock").addEventListener("click", unlockPrivacy);
byId("save-privacy").addEventListener("click", savePrivacyPreferences);
byId("select-local-provider").addEventListener("click", () => {
  updateVisionProvider("ollama", false);
});
byId("select-cloud-provider").addEventListener("click", openProviderConsentDialog);
byId("provider-cloud-consent").addEventListener("change", (event) => {
  byId("provider-consent-confirm").disabled = event.currentTarget.checked !== true;
});
byId("provider-consent-cancel").addEventListener("click", closeProviderConsentDialog);
byId("provider-consent-confirm").addEventListener("click", async () => {
  if (byId("provider-cloud-consent").checked !== true) return;
  closeProviderConsentDialog();
  await updateVisionProvider("openai", true);
});
byId("provider-consent-dialog").addEventListener("cancel", () => {
  byId("provider-cloud-consent").checked = false;
  byId("provider-consent-confirm").disabled = true;
});
byId("preview-retention").addEventListener("click", previewRetention);
byId("apply-retention").addEventListener("click", applyRetention);
byId("delete-all-history").addEventListener("click", deleteAllHistory);
byId("preview-qa-retention").addEventListener("click", previewQuestionAnswerRetention);
byId("apply-qa-retention").addEventListener("click", applyQuestionAnswerRetention);
byId("delete-all-qa-history").addEventListener("click", deleteAllQuestionAnswerHistory);
byId("create-backup").addEventListener("click", createBackup);
byId("restore-file").addEventListener("change", chooseRestoreFile);
byId("validate-backup").addEventListener("click", validateRestoreFile);
byId("restore-backup").addEventListener("click", restoreBackup);
byId("pairing-form").addEventListener("submit", pairDashboardBrowser);
byId("auth-open").addEventListener("click", () => {
  openPairingDialog("Enter a new administrator-created pairing code.");
});
byId("auth-cancel").addEventListener("click", closePairingDialog);
byId("auth-logout").addEventListener("click", logoutDashboard);
["pairing-code", "administrator-code"].forEach((id) => {
  byId(id).addEventListener("input", (event) => {
    event.currentTarget.value = event.currentTarget.value.replace(/[^0-9]/g, "").slice(0, 8);
  });
});

function startDashboard() {
  if (authenticationState.dashboardStarted) return;
  authenticationState.dashboardStarted = true;
  window.setInterval(refreshLatestFrameAndTimeline, 1000);
  window.setInterval(checkLiveCamera, 3000);
  window.setInterval(monitorLiveVideoHealth, 2000);
}

function dashboardViewFromLocation() {
  const hash = window.location.hash.replace(/^#/, "");
  return DASHBOARD_HASH_VIEWS[hash] || "dashboard";
}

function showDashboardView(view, { updateHistory = false, focusHeading = false } = {}) {
  const nextView = DASHBOARD_VIEWS.has(view) ? view : "dashboard";
  document.querySelectorAll("[data-dashboard-section]").forEach((section) => {
    section.hidden = section.dataset.dashboardSection !== nextView;
  });
  document.querySelectorAll("[data-dashboard-heading]").forEach((heading) => {
    heading.hidden = heading.dataset.dashboardHeading !== nextView;
  });
  document.querySelectorAll("[data-nav-link]").forEach((link) => {
    if (link.dataset.dashboardTarget === nextView) {
      link.setAttribute("aria-current", "page");
    } else {
      link.removeAttribute("aria-current");
    }
  });
  byId("settings-open").setAttribute("aria-pressed", String(nextView === "settings"));
  document.body.dataset.dashboardView = nextView;
  activeDashboardView = nextView;
  if (updateHistory) window.history.pushState({ dashboardView: nextView }, "", `#${nextView}`);
  if (focusHeading) {
    window.scrollTo({ top: 0, behavior: "instant" });
    byId(`${nextView}-view-title`)?.focus({ preventScroll: true });
  }
}

function initializeNavigationState() {
  document.querySelectorAll("[data-dashboard-target]").forEach((control) => {
    control.addEventListener("click", (event) => {
      if (control instanceof HTMLAnchorElement) event.preventDefault();
      const view = control.dataset.dashboardTarget;
      if (!DASHBOARD_VIEWS.has(view) || view === activeDashboardView) return;
      showDashboardView(view, { updateHistory: true, focusHeading: true });
    });
  });
  window.addEventListener("popstate", () => {
    showDashboardView(dashboardViewFromLocation(), { focusHeading: true });
  });
  showDashboardView(dashboardViewFromLocation());
}

window.addEventListener("norya:localechange", () => {
  const locale = dashboardLocale();
  if (["en", "fr", "ar"].includes(locale)) byId("ask-language").value = locale;
  if (!authenticationState.dashboardStarted || !dashboardRequestsAllowed()) return;
  updateAuthenticatedSessionStatus();
  Promise.all([loadOverview(), loadTimeline(true), loadLatestFrame()]).catch(() => {});
  if (privacyState.unlocked) loadQuestionHistory(true);
  updateProducerDiagnostics(liveViewer.serverSource);
  updateVisionProviderInterface();
  const liveState = byId("live-state");
  setLiveMonitorState(liveState.dataset.state || "waiting", liveState.dataset.messageSource || "Waiting for camera");
});

window.addEventListener("pagehide", () => closeLiveViewer());
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden") {
    closeLiveViewer();
    return;
  }
  checkLiveCamera();
});

initializeNavigationState();
if (["en", "fr", "ar"].includes(dashboardLocale())) {
  byId("ask-language").value = dashboardLocale();
}
initializeAuthentication();
