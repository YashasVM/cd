import { codeLookupPath, isShortCode, shortCodeFromInput, parseCapability, shareUrlFromCapability } from './agent-code.js';
import { startRelaySend } from './relay-sender.js';
import { createZipBundle, fileSource } from './zip-bundle.js';
import { startQrScanner } from './qr-scanner.js';
import { formatCountdown } from './share.js';

if ('serviceWorker' in navigator) {
  // Register after first paint/idle so the install never contends with app
  // boot (or an in-progress transfer) for bandwidth and CPU.
  const registerSw = () => {
    navigator.serviceWorker.register('/sw.js').catch(() => {
      // Offline shell support is optional; transfers still work without it.
    });
  };
  const scheduleRegistration = () => warmUpOnIdle(registerSw);
  if (document.readyState === 'complete') scheduleRegistration();
  else window.addEventListener('load', scheduleRegistration, { once: true });
}

let qrCodeModulePromise;

function loadQrCode() {
  qrCodeModulePromise ??= import('qrcode')
    .then((module) => module.default || module)
    .catch((error) => {
      qrCodeModulePromise = undefined;
      throw error;
    });
  return qrCodeModulePromise;
}

function warmUpOnIdle(task) {
  if ('requestIdleCallback' in window) {
    requestIdleCallback(task, { timeout: 5000 });
  } else {
    setTimeout(task, 1500);
  }
}

// Fetch the QR renderer during idle so the share panel paints instantly after
// file selection instead of stalling on a dynamic import.
warmUpOnIdle(() => {
  loadQrCode().catch(() => {
    // Retried on demand when files are selected.
  });
});

const PROGRESS_UPDATE_INTERVAL = 120;

// Agent-relay links (from `cdx send` or a browser send) look like
// https://cd.yash0.in/s/<22 chars>#v1.<43 chars>. The room lives on the
// sender's origin, so receivers open the pasted link as-is.
const AGENT_LINK_PATH = /^\/s\/([A-Za-z0-9_-]{22})\/?$/;
const AGENT_LINK_KEY = /^v1\.([A-Za-z0-9_-]{43})$/;
const RESUME_LINK_KEY = /^v2\.([A-Za-z0-9_-]{43})$/;
const AGENT_BARE_CODE = /^([A-Za-z0-9_-]{22})#v1\.([A-Za-z0-9_-]{43})$/;

function agentShareUrlFromInput(value) {
  const raw = String(value ?? '').trim();
  if (!raw || (!raw.includes('#v1.') && !raw.includes('#v2.'))) return '';
  const candidates = [raw];
  for (const token of raw.split(/[\s"'<>]+/)) {
    if (token && token !== raw) candidates.push(token);
  }
  for (const candidate of candidates) {
    const bare = AGENT_BARE_CODE.exec(candidate);
    if (bare) return `${window.location.origin}/s/${bare[1]}#v1.${bare[2]}`;
    try {
      const url = new URL(candidate, window.location.href);
      // Only web links: `javascript:/s/...` would otherwise pass the path check.
      if (url.protocol !== 'https:' && url.protocol !== 'http:') continue;
      const path = AGENT_LINK_PATH.exec(url.pathname);
      const key = AGENT_LINK_KEY.exec(url.hash.slice(1));
      const resumeKey = RESUME_LINK_KEY.exec(url.hash.slice(1));
      if (path && (key || resumeKey)) return url.toString();
    } catch { /* Not a URL; try the next candidate. */ }
  }
  return '';
}

const els = {
  appState: document.getElementById('app-state'),
  sendModeBtn: document.getElementById('send-mode-btn'),
  receiveModeBtn: document.getElementById('receive-mode-btn'),
  senderView: document.getElementById('sender-view'),
  receiverView: document.getElementById('receiver-view'),
  dropZone: document.getElementById('drop-zone'),
  fileInput: document.getElementById('file-input'),
  selectFileBtn: document.getElementById('select-file-btn'),
  senderFileInfo: document.getElementById('sender-file-info'),
  senderCodeSection: document.getElementById('sender-code-section'),
  shareCode: document.getElementById('share-code'),
  shareCodeKicker: document.getElementById('share-code-kicker'),
  shareQr: document.getElementById('share-qr'),
  senderStatus: document.getElementById('sender-status'),
  senderWaitCancelBtn: document.getElementById('sender-wait-cancel-btn'),
  senderProgress: document.getElementById('sender-progress'),
  senderCancelBtn: document.getElementById('sender-cancel-btn'),
  senderError: document.getElementById('sender-error'),
  senderErrorMessage: document.querySelector('#sender-error .error-message'),
  senderRetryBtn: document.getElementById('sender-retry-btn'),
  receiveCommand: document.getElementById('receive-command'),
  copyCmdBtn: document.getElementById('copy-cmd-btn'),
  senderComplete: document.getElementById('sender-complete'),
  senderCompleteMessage: document.getElementById('sender-complete-message'),
  senderCompleteDetail: document.getElementById('sender-complete-detail'),
  sendAnotherBtn: document.getElementById('send-another-btn'),
  receiverInputSection: document.getElementById('receiver-input-section'),
  codeInput: document.getElementById('code-input'),
  connectBtn: document.getElementById('connect-btn'),
  scanQrBtn: document.getElementById('scan-qr-btn'),
  stopScanBtn: document.getElementById('stop-scan-btn'),
  scannerStatus: document.getElementById('scanner-status'),
  qrReader: document.getElementById('qr-reader'),
  qrVideo: document.getElementById('qr-video'),
  scannerLive: document.getElementById('scanner-live'),
  receiverConnecting: document.getElementById('receiver-connecting'),
  receiverConnectingCancelBtn: document.getElementById('receiver-connecting-cancel-btn'),
  receiverError: document.getElementById('receiver-error'),
  retryBtn: document.getElementById('retry-btn'),
  receiverRelay: document.getElementById('receiver-relay'),
  receiverRelayPanel: document.getElementById('receiver-relay-panel'),
  relayDoneBtn: document.getElementById('relay-done-btn')
};

const STATE_LABELS = {
  idle: 'ready',
  connecting: 'connecting',
  waiting: 'waiting for receiver',
  transferring: 'transferring',
  saving: 'saving',
  verifying: 'verifying receipt',
  complete: 'done',
  failed: 'failed'
};
// Closing the tab mid-transfer kills it, so the browser asks first.
const BUSY_STATES = new Set(['connecting', 'waiting', 'transferring', 'saving', 'verifying']);
const BASE_TITLE = document.title;

function setState(state) {
  els.appState.textContent = STATE_LABELS[state] || state;
  els.appState.dataset.state = state;
  const busy = BUSY_STATES.has(state);
  els.sendModeBtn.disabled = busy && els.receiveModeBtn.getAttribute('aria-selected') === 'true';
  els.receiveModeBtn.disabled = busy && els.sendModeBtn.getAttribute('aria-selected') === 'true';
  els.senderCancelBtn.hidden = !busy || els.senderView.classList.contains('hidden');
  if (state === 'complete') document.title = `Done · ${BASE_TITLE}`;
  else if (state === 'failed') document.title = `Failed · ${BASE_TITLE}`;
  else if (state !== 'transferring') document.title = BASE_TITLE;
}

window.addEventListener('beforeunload', (event) => {
  if (BUSY_STATES.has(els.appState.dataset.state)) event.preventDefault();
});

// shortenMiddle keeps both ends of a long filename, where the extension and
// the distinguishing suffix usually are.
function shortenMiddle(text, max = 32) {
  if (text.length <= max) return text;
  const keep = max - 1;
  return `${text.slice(0, Math.ceil(keep / 2))}…${text.slice(-Math.floor(keep / 2))}`;
}

function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

async function copyText(text, button, doneLabel) {
  const original = button.textContent;
  try { await navigator.clipboard.writeText(text); }
  catch { button.textContent = 'Select and copy above'; setTimeout(() => { button.textContent = original; }, 1800); return; }
  button.textContent = doneLabel;
  button.classList.add('copied');
  setTimeout(() => {
    button.textContent = original;
    button.classList.remove('copied');
  }, 1400);
}

function setFileInfo(container, title, size, subtitle) {
  container.querySelector('.file-name').textContent = title;
  container.querySelector('.file-size').textContent = size;
  container.querySelector('.file-subtext').textContent = subtitle || '';
  container.classList.remove('hidden');
}
// Progress DOM nodes are cached per container: updateProgress runs on every
// throttled tick during a transfer, so re-querying the DOM each time is pure
// overhead on the hot path.
const progressRefs = new WeakMap();

function refsForProgress(container) {
  let refs = progressRefs.get(container);
  if (!refs) {
    refs = {
      fill: container.querySelector('.progress-fill'),
      bar: container.querySelector('.progress-bar'),
      percent: container.querySelector('.progress-percent'),
      speed: container.querySelector('.progress-speed'),
      transferred: container.querySelector('.progress-transferred'),
      eta: container.querySelector('.progress-eta'),
      emaSpeed: 0
    };
    progressRefs.set(container, refs);
  }
  return refs;
}

function formatEta(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return '–';
  if (seconds < 1) return '<1s';
  if (seconds < 60) return `${Math.ceil(seconds)}s`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ${Math.round(seconds % 60)}s`;
  return `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
}

function resetProgress(container) {
  const refs = refsForProgress(container);
  refs.emaSpeed = 0;
  refs.fill.style.transform = 'scaleX(0)';
  refs.bar.setAttribute('aria-valuenow', '0');
  refs.percent.textContent = '0%';
  refs.speed.textContent = '–';
  refs.transferred.textContent = '–';
  if (refs.eta) refs.eta.textContent = '–';
}

function updateProgress(container, bytes, total, startedAt, force, lastUpdateRef) {
  if (!startedAt) return lastUpdateRef.value;

  const now = performance.now();
  if (!force && now - lastUpdateRef.value < PROGRESS_UPDATE_INTERVAL) {
    return lastUpdateRef.value;
  }

  const refs = refsForProgress(container);
  const percent = total === 0 ? 100 : Math.min((bytes / total) * 100, 100);
  const elapsed = Math.max((Date.now() - startedAt) / 1000, 0.001);
  const instantSpeed = bytes / elapsed;
  // Exponential moving average: per-chunk timing is noisy, and a flickering
  // speed readout makes the transfer feel slower than it is.
  refs.emaSpeed = refs.emaSpeed === 0 ? instantSpeed : refs.emaSpeed * 0.7 + instantSpeed * 0.3;

  // transform (not width) keeps the bar animation on the compositor thread.
  refs.fill.style.transform = `scaleX(${percent / 100})`;
  refs.bar.style.setProperty('--progress', `${percent}%`);
  refs.bar.setAttribute('aria-valuenow', percent.toFixed(1));
  refs.percent.textContent = `${percent.toFixed(1)}%`;
  document.title = `${Math.floor(percent)}% · ${BASE_TITLE}`;
  // No speed until bytes move: "0 B/s" while connecting reads as a stall.
  refs.speed.textContent = bytes > 0 ? `${formatSize(refs.emaSpeed)}/s` : '–';
  refs.transferred.textContent = `${formatSize(bytes)} / ${formatSize(total)}`;
  if (refs.eta) {
    refs.eta.textContent = bytes >= total || refs.emaSpeed <= 0 ? '–' : formatEta((total - bytes) / refs.emaSpeed);
  }

  return now;
}

function receiveCommand(value) { return `cdx receive ${value.code || `'${value.url}'`}`; }

// Browser and CLI handoffs share one transfer protocol.
els.senderProgress.after(els.senderStatus, els.senderCancelBtn);
els.senderCancelBtn.hidden = true;

const Sender = (() => {
  let active = null;
  let files = [];
  let share = null;
  let totalSize = 0;
  let bundleDate = new Date();
  let generation = 0;
  let startedAt = 0;
  const lastProgressUpdate = { value: 0 };

  // A non-v2 share waits up to 15 minutes for a receiver; a 1-second tick
  // keeps a live countdown in the status line until the state leaves waiting.
  const WAIT_SECONDS = 15 * 60;
  let waitCountdownTimer = null;
  function clearWaitCountdown() {
    if (waitCountdownTimer !== null) {
      clearInterval(waitCountdownTimer);
      waitCountdownTimer = null;
    }
  }
  function startWaitCountdown() {
    clearWaitCountdown();
    let remaining = WAIT_SECONDS;
    els.senderStatus.textContent = `Waiting for the receiver · ${formatCountdown(remaining)} left`;
    waitCountdownTimer = setInterval(() => {
      remaining -= 1;
      if (remaining <= 0) {
        clearWaitCountdown();
        els.senderStatus.textContent = `Waiting for the receiver · ${formatCountdown(0)} left`;
        return;
      }
      els.senderStatus.textContent = `Waiting for the receiver · ${formatCountdown(remaining)} left`;
    }, 1000);
  }

  function init(selectedFiles) {
    if (BUSY_STATES.has(els.appState.dataset.state)) return;
    reset();
    bundleDate = new Date();
    files = selectedFiles.filter(Boolean);
    if (files.length === 0) return;
    totalSize = files.reduce((sum, item) => sum + item.size, 0);
    launch();
  }

  function launch() {
    if (!files.length || BUSY_STATES.has(els.appState.dataset.state)) return;
    els.senderError.classList.add('hidden');
    startedAt = 0;
    lastProgressUpdate.value = 0;
    els.senderProgress.querySelector('.progress-mode').textContent = 'sending';
    resetProgress(els.senderProgress);
    let source;
    try {
      source = files.length === 1 ? fileSource(files[0]) : createZipBundle(files, { now: bundleDate });
    } catch (error) {
      failSend(error.message || 'Could not prepare these files. Choose them again.');
      return;
    }
    els.dropZone.classList.add('hidden');
    renderSelectionSummary(source);

    const current = ++generation;
    const hooks = {
      onShare(value) {
        if (current !== generation) return;
        share = value;
        els.shareCode.textContent = value.code;
        els.shareCodeKicker.textContent = 'share this code';
        els.senderCodeSection.querySelector('.code-help').textContent = 'On the other device, open CD and enter this code in Receive, or scan the QR.';
        els.receiveCommand.textContent = receiveCommand(value);
        els.senderCodeSection.classList.remove('hidden');
        startWaitCountdown();
        void renderQr(value.url, current);
      },
      onState(state) {
        if (current !== generation) return;
        if (state !== 'waiting') clearWaitCountdown();
        if (state === 'transferring' && !startedAt) {
          startedAt = Date.now();
          els.senderCodeSection.classList.add('hidden');
          els.senderProgress.classList.remove('hidden');
        }
        if (state === 'verifying') {
          els.senderProgress.querySelector('.progress-mode').textContent = 'verifying receipt';
        }
        if (state !== 'complete') setState(state);
      },
      onStatus(text) {
        if (current !== generation) return;
        // The live countdown owns the status line while waiting for a receiver.
        if (waitCountdownTimer !== null) return;
        els.senderStatus.textContent = text;
      },
      onProgress(done, total) {
        if (current !== generation) return;
        lastProgressUpdate.value = updateProgress(els.senderProgress, done, total, startedAt || Date.now(), done === total, lastProgressUpdate);
      }
    };
    setState('connecting');
    try {
      active = startRelaySend(source, hooks);
    } catch (error) { failSend(error.message); return; }
    active.done.then(() => {
      if (current === generation) showComplete();
    }, (error) => {
      if (current === generation && error.message !== 'Transfer canceled.') failSend(error.message);
    });
  }

  function renderSelectionSummary(source) {
    if (files.length === 1) {
      setFileInfo(els.senderFileInfo, files[0].name, formatSize(files[0].size), '');
      return;
    }
    const previewNames = files.slice(0, 3).map((item) => item.name).join(', ');
    const remaining = files.length - 3;
    const suffix = remaining > 0 ? ` + ${remaining} more` : '';
    setFileInfo(els.senderFileInfo, `${files.length} files`, formatSize(totalSize), `${previewNames}${suffix} · arrives as ${source.name}`);
  }

  async function renderQr(code, current) {
    const QRCode = await loadQrCode().catch(() => null);
    if (!QRCode || current !== generation) return;
    await QRCode.toCanvas(els.shareQr, code, {
      margin: 2,
      width: 220,
      color: { dark: '#0d0503', light: '#e4d4b6' }
    });
  }

  function showComplete() {
    els.senderCodeSection.classList.add('hidden');
    els.senderProgress.classList.add('hidden');
    els.senderFileInfo.classList.add('hidden');
    els.senderComplete.classList.remove('hidden');
    els.senderCompleteMessage.textContent = files.length === 1 ? 'File received and verified' : `${files.length} files received and verified`;
    els.senderCompleteDetail.textContent = files.length === 1
      ? `${shortenMiddle(files[0].name, 48)} · ${formatSize(totalSize)}`
      : formatSize(totalSize);
    setState('complete');
  }

  function failSend(message) {
    els.senderCodeSection.classList.add('hidden');
    els.senderProgress.classList.add('hidden');
    els.senderFileInfo.classList.add('hidden');
    els.senderErrorMessage.textContent = message;
    els.senderError.classList.remove('hidden');
    setState('failed');
  }

  function cancel() {
    reset();
    setState('idle');
  }

  function reset() {
    generation += 1;
    clearWaitCountdown();
    active?.cancel();
    active = null;
    files = [];
    els.fileInput.value = '';
    share = null;
    totalSize = 0;
    startedAt = 0;
    lastProgressUpdate.value = 0;
    els.dropZone.classList.remove('hidden');
    els.senderFileInfo.classList.add('hidden');
    els.senderCodeSection.classList.add('hidden');
    els.senderProgress.classList.add('hidden');
    els.senderComplete.classList.add('hidden');
    els.senderError.classList.add('hidden');
    els.senderStatus.textContent = '';
    els.shareCodeKicker.textContent = 'share this code';
    els.senderProgress.querySelector('.progress-mode').textContent = 'sending';
    els.receiveCommand.hidden = false;
    els.copyCmdBtn.hidden = false;
    resetProgress(els.senderProgress);
  }

  return {
    init,
    launch,
    reset,
    cancel,
    copyLink: () => share && copyText(share.code ? `${window.location.origin}/#${share.code}` : share.url, document.getElementById('copy-link-btn'), 'Copied'),
    copyShortCode: () => share?.code && copyText(share.code, document.getElementById('copy-short-code-btn'), 'Copied'),
    copyCommand: () => share && copyText(receiveCommand(share), els.copyCmdBtn, 'Copied')
  };
})();

const Receiver = (() => {
  let transferGeneration = 0;
  let transferCancelled = false;
  let stopRelay = null;
  let relayGeneration = 0;

  function connect(rawCode) {
    const agentUrl = agentShareUrlFromInput(rawCode);
    if (agentUrl) {
      void openRelay(agentUrl);
      return;
    }
    const short = shortCodeFromInput(rawCode);
    if (!short) {
      els.scannerStatus.textContent = 'That isn’t a code. Codes are 5 digits, or paste the sender’s link.';
      els.codeInput.setAttribute('aria-invalid', 'true');
      els.codeInput.focus();
      return;
    }

    els.codeInput.removeAttribute('aria-invalid');
    void stopScanner();
    closeRelay();
    transferGeneration += 1;
    transferCancelled = false;
    const connectionGeneration = transferGeneration;
    els.receiverInputSection.classList.add('hidden');
    els.receiverError.classList.add('hidden');
    els.receiverConnecting.classList.remove('hidden');
    els.codeInput.value = short;
    setState('connecting');
    void connectShortCode(connectionGeneration, short);
  }

  // Short numeric codes resolve through the relay directory to a transfer,
  // then open the relay receiver inline.
  async function connectShortCode(connectionGeneration, code) {
    let response;
    try {
      response = await fetch(codeLookupPath(code));
    } catch {
      if (connectionGeneration !== transferGeneration) return;
      showError('Could not reach CD. Check your connection and try again.');
      return;
    }
    if (connectionGeneration !== transferGeneration || transferCancelled) return;
    if (response.status === 404) {
      showError('No transfer with that code. Check the digits, or ask the sender for a new one.');
      return;
    }
    if (!response.ok) {
      showError('Connection failed. Try again.');
      return;
    }
    let capability;
    try {
      capability = parseCapability(await response.json());
    } catch {
      showError('No transfer with that code. Check the digits, or ask the sender for a new one.');
      return;
    }
    void openRelay(shareUrlFromCapability(capability.origin ?? window.location.origin, capability.transferId, capability.key, capability.version));
  }

  // Relay transfers (links and numeric codes) run inline in this tab. The
  // relay socket is same-origin, so links to another host still navigate.
  async function openRelay(url) {
    const target = new URL(url, window.location.href);
    if (target.origin !== window.location.origin) {
      if (target.protocol === 'https:' || target.protocol === 'http:') window.location.href = target.href;
      else showError('That isn’t a CD link.');
      return;
    }
    void stopScanner();
    const generation = ++relayGeneration;
    els.codeInput.value = '';
    els.codeInput.removeAttribute('aria-invalid');
    els.receiverInputSection.classList.add('hidden');
    els.receiverError.classList.add('hidden');
    els.receiverConnecting.classList.remove('hidden');
    let mountRelayReceiver;
    try {
      ({ mountRelayReceiver } = await import('./share.js'));
    } catch {
      if (generation === relayGeneration) showError('Could not load the receiver. Check your connection and try again.');
      return;
    }
    if (generation !== relayGeneration) return;
    els.receiverConnecting.classList.add('hidden');
    els.receiverRelay.classList.remove('hidden');
    setState('connecting');
    stopRelay = mountRelayReceiver(els.receiverRelayPanel, url, {
      autoReceive: true,
      hooks: {
        onState: setState,
        onProgress(received, total, percent) {
          document.title = `${Math.floor(percent)}% · ${BASE_TITLE}`;
        },
        onCancel: () => Receiver.reset()
      }
    });
  }

  function closeRelay() {
    relayGeneration += 1;
    stopRelay?.();
    stopRelay = null;
    els.receiverRelay.classList.add('hidden');
    els.receiverRelayPanel.replaceChildren();
  }

  function showError(message) {
    transferCancelled = true;
    closeRelay();
    els.receiverConnecting.classList.add('hidden');
    els.receiverInputSection.classList.add('hidden');
    els.receiverError.querySelector('.error-message').textContent = message;
    els.receiverError.classList.remove('hidden');
    setState('failed');
  }

  function reset() {
    transferGeneration += 1;
    transferCancelled = true;
    closeRelay();
    els.receiverInputSection.classList.remove('hidden');
    els.receiverConnecting.classList.add('hidden');
    els.receiverError.classList.add('hidden');
    els.codeInput.value = '';
    setState('idle');
  }

  return {
    connect,
    openRelay,
    reset
  };
})();

let stopCamera = null;
let scannerGeneration = 0;

function closeScannerView() {
  stopCamera?.();
  stopCamera = null;
  els.qrReader.classList.add('hidden');
  document.documentElement.classList.remove('scanning');
}

async function startScanner() {
  const generation = ++scannerGeneration;
  els.scannerLive.textContent = 'Starting the camera…';
  els.qrReader.classList.remove('hidden');
  document.documentElement.classList.add('scanning');
  els.stopScanBtn.focus();
  try {
    const stop = await startQrScanner(els.qrVideo, (text) => {
      if (generation !== scannerGeneration) return true;
      const value = text.trim();
      // Anything the Receive box accepts: a numeric code or a private /s/ link.
      if (!shortCodeFromInput(value) && !agentShareUrlFromInput(value)) {
        els.scannerLive.textContent = 'That QR code isn’t from CD. Point at the code on the sender’s screen.';
        return false;
      }
      scannerGeneration += 1;
      closeScannerView();
      if (navigator.vibrate) navigator.vibrate(40);
      Receiver.connect(value);
      return true;
    });
    if (generation !== scannerGeneration) {
      stop();
      return;
    }
    stopCamera = stop;
    els.scannerLive.textContent = 'Point it at the QR code on the sender’s screen.';
  } catch (error) {
    if (generation !== scannerGeneration) return;
    closeScannerView();
    els.scannerStatus.textContent = error?.name === 'NotAllowedError'
      ? 'Camera access was blocked. Allow it in your browser settings, or type the code.'
      : 'No camera available. Type the code instead.';
  }
}

function stopScanner() {
  scannerGeneration += 1;
  closeScannerView();
}

function switchToSendMode() {
  if (els.sendModeBtn.getAttribute('aria-selected') === 'true') return;
  els.sendModeBtn.tabIndex = 0;
  els.receiveModeBtn.tabIndex = -1;
  els.sendModeBtn.classList.add('active');
  els.receiveModeBtn.classList.remove('active');
  els.sendModeBtn.setAttribute('aria-selected', 'true');
  els.receiveModeBtn.setAttribute('aria-selected', 'false');
  els.senderView.classList.add('active');
  els.senderView.classList.remove('hidden');
  els.receiverView.classList.remove('active');
  els.receiverView.classList.add('hidden');
  void stopScanner();
  Receiver.reset();
  setState('idle');
}

function switchToReceiveMode() {
  if (els.receiveModeBtn.getAttribute('aria-selected') === 'true') return;
  els.receiveModeBtn.tabIndex = 0;
  els.sendModeBtn.tabIndex = -1;
  els.receiveModeBtn.classList.add('active');
  els.sendModeBtn.classList.remove('active');
  els.receiveModeBtn.setAttribute('aria-selected', 'true');
  els.sendModeBtn.setAttribute('aria-selected', 'false');
  els.receiverView.classList.add('active');
  els.receiverView.classList.remove('hidden');
  els.senderView.classList.remove('active');
  els.senderView.classList.add('hidden');
  Sender.reset();
  setState('idle');
}

els.sendModeBtn.addEventListener('click', switchToSendMode);
els.receiveModeBtn.addEventListener('click', switchToReceiveMode);

for (const tab of [els.sendModeBtn, els.receiveModeBtn]) {
  tab.addEventListener('keydown', (event) => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault();
    const next = event.key === 'Home' ? els.sendModeBtn
      : event.key === 'End' ? els.receiveModeBtn
      : tab === els.sendModeBtn ? els.receiveModeBtn : els.sendModeBtn;
    next.click();
    next.focus();
  });
}

els.selectFileBtn.addEventListener('click', (event) => {
  event.stopPropagation();
  els.fileInput.click();
});
els.dropZone.addEventListener('click', () => els.fileInput.click());
els.fileInput.addEventListener('change', (event) => Sender.init(Array.from(event.target.files)));

document.getElementById('copy-link-btn').addEventListener('click', () => void Sender.copyLink().catch(() => { els.senderStatus.textContent = 'Copy the link from the receive command above.'; }));
document.getElementById('copy-short-code-btn').addEventListener('click', () => void Sender.copyShortCode().catch(() => { els.senderStatus.textContent = 'Select and copy the code above.'; }));
els.sendAnotherBtn.addEventListener('click', () => {
  Sender.reset();
  els.fileInput.value = '';
  setState('idle');
});
els.senderCancelBtn.addEventListener('click', () => Sender.cancel());
els.senderWaitCancelBtn.addEventListener('click', () => Sender.cancel());
els.senderRetryBtn.addEventListener('click', () => { setState('idle'); Sender.launch(); });
document.getElementById('choose-different-btn').addEventListener('click', () => { Sender.reset(); els.fileInput.value = ''; setState('idle'); els.fileInput.click(); });
els.copyCmdBtn.addEventListener('click', () => void Sender.copyCommand());

let autoConnectTimer = null;

function connectEnteredCode() {
  clearTimeout(autoConnectTimer);
  els.codeInput.blur();
  Receiver.connect(els.codeInput.value);
}

els.connectBtn.addEventListener('click', connectEnteredCode);
els.codeInput.addEventListener('keydown', (event) => {
  if (event.key === 'Enter') connectEnteredCode();
});
els.codeInput.addEventListener('input', (event) => {
  clearTimeout(autoConnectTimer);
  const raw = event.target.value;
  // Agent links (from `cdx send`) open the relay receiver instead of
  // being cleaned into a P2P code. Check before mangling the pasted text.
  const agentUrl = agentShareUrlFromInput(raw);
  if (agentUrl) {
    Receiver.openRelay(agentUrl);
    return;
  }
  const short = shortCodeFromInput(raw);
  event.target.value = short || raw.replace(/\D+/g, '').slice(0, 5);
  els.codeInput.removeAttribute('aria-invalid');
  // Five digits is the longest numeric code, so nothing else is coming.
  const enteredCode = event.target.value.trim();
  // A whole code inserted by autofill is complete, like an explicit paste.
  // Keep the delay for typing four digits, which may become a five-digit code.
  const insertedWholeCode = typeof event.data === 'string' && event.data.length >= 4 || event.inputType === 'insertReplacementText';
  if (/^\d{5}$/.test(enteredCode) || /^\d{4}$/.test(enteredCode) && insertedWholeCode) connectEnteredCode();
  else if (/^\d{4}$/.test(event.target.value.trim())) {
    autoConnectTimer = setTimeout(() => {
      if (!els.receiverInputSection.classList.contains('hidden') &&
          els.receiveModeBtn.getAttribute('aria-selected') === 'true') connectEnteredCode();
    }, 800);
  }
});
els.codeInput.addEventListener('paste', (event) => {
  clearTimeout(autoConnectTimer);
  event.preventDefault();
  const text = (event.clipboardData || window.clipboardData).getData('text');
  const agentUrl = agentShareUrlFromInput(text);
  if (agentUrl) {
    Receiver.openRelay(agentUrl);
    return;
  }
  els.codeInput.value = shortCodeFromInput(text) || text.replace(/\D+/g, '').slice(0, 5);
  els.codeInput.removeAttribute('aria-invalid');
  // A pasted code is complete; don't make people find the Connect button.
  if (isShortCode(els.codeInput.value)) Receiver.connect(els.codeInput.value);
});

els.scanQrBtn.addEventListener('click', () => void startScanner());
els.stopScanBtn.addEventListener('click', () => stopScanner());
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && !els.qrReader.classList.contains('hidden')) stopScanner();
});
els.relayDoneBtn.addEventListener('click', () => Receiver.reset());
els.retryBtn.addEventListener('click', () => Receiver.reset());
els.receiverConnectingCancelBtn.addEventListener('click', () => Receiver.reset());

// Pasting files anywhere on the Send tab starts a transfer immediately.
window.addEventListener('paste', (event) => {
  if (!els.senderView.classList.contains('active') || BUSY_STATES.has(els.appState.dataset.state)) return;
  const files = Array.from(event.clipboardData?.files || []).filter(Boolean);
  if (files.length > 0) Sender.init(files);
});

// Files dropped anywhere on the page start a send, not just on the drop
// zone. Only while nothing else is in flight; elsewhere drops are swallowed
// so the browser doesn't navigate away to the file.
function acceptsFileDrop(event) {
  if (!Array.from(event.dataTransfer?.types || []).includes('Files')) return false;
  if (els.appState.dataset.state !== 'idle') return false;
  return els.senderView.classList.contains('active')
    ? !els.dropZone.classList.contains('hidden')
    : !els.receiverInputSection.classList.contains('hidden');
}

let dragDepth = 0;
function setDragging(on) {
  document.body.classList.toggle('dragging-files', on);
  els.dropZone.classList.toggle('drag-over', on);
}
window.addEventListener('dragenter', (event) => {
  if (!acceptsFileDrop(event)) return;
  dragDepth++;
  setDragging(true);
});
window.addEventListener('dragleave', () => {
  if (dragDepth === 0) return;
  dragDepth--;
  if (dragDepth === 0) setDragging(false);
});
window.addEventListener('dragover', (event) => {
  event.preventDefault();
  if (event.dataTransfer) event.dataTransfer.dropEffect = acceptsFileDrop(event) ? 'copy' : 'none';
});
window.addEventListener('drop', (event) => {
  event.preventDefault();
  dragDepth = 0;
  setDragging(false);
  if (!acceptsFileDrop(event)) return;
  const files = Array.from(event.dataTransfer.files);
  if (files.length === 0) return;
  switchToSendMode();
  Sender.init(files);
});

// A share link from `cdx send` carries its numeric code in the fragment
// (https://cd.yash0.in/#48291), so opening it starts the receive.
const initialShortCode = shortCodeFromInput(window.location.hash.slice(1));
if (isShortCode(initialShortCode)) {
  history.replaceState(null, '', window.location.pathname);
  switchToReceiveMode();
  els.codeInput.value = initialShortCode;
  Receiver.connect(initialShortCode);
} else {
  setState('idle');
}
