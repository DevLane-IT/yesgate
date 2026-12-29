"use strict";

const MESSAGES = {
  "already-set-up": "A passkey is already registered.",
  "authority-unavailable": "The approval service does not answer.",
  "browser-too-old": "This browser cannot use a passkey on this page. Update it, or use another browser.",
  "ceremony-expired": "That took too long. Start again.",
  "label-refused": "Give the passkey a name of 1 to 40 characters.",
  "last-passkey": "This is the only passkey. Add another one before removing it.",
  "log-unavailable": "The audit log cannot be written, so nothing can be approved. Check the disk of the state volume.",
  "no-passkey": "No passkey is registered yet.",
  "not-stopped": "Nothing is stopped.",
  "page-out-of-date": "The page was out of date. Read the request again.",
  "passkey-already-known": "This passkey was already used here. Create another one.",
  "passkey-refused": "This passkey was not accepted.",
  "request-approved": "This request is already approved.",
  "request-cancelled": "This request was cancelled by a stop.",
  "request-expired": "This request has expired.",
  "request-finished": "This request has already run.",
  "request-lost": "This request has started, and its result was never received.",
  "request-refused": "This request was already refused.",
  "request-running": "This request is already running.",
  "setup-code-expired": "This setup code no longer works. Restart the authority to get a new one.",
  "setup-code-wrong": "This is not the setup code.",
  "stopped": "Everything is stopped.",
  "storage-unavailable": "The state cannot be read or saved. Check the disk of the state volume.",
  "unknown-passkey": "This passkey is no longer registered.",
  "unknown-request": "This request no longer exists. The approval service may have restarted.",
};
const STATES = {
  approved: "Approved, about to run", running: "Running", refused: "Refused", expired: "Expired",
  cancelled: "Cancelled by a stop", lost: "Started, no result received",
};
const OUTCOMES = { timeout: "Stopped: time limit reached", stopped: "Stopped by you", "not-started": "Could not start" };

const $ = (id) => document.getElementById(id);
let busy = false;
let shown = "";
let failing = false;

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function button(text, className, action) {
  const node = el("button", text, className);
  node.type = "button";
  node.addEventListener("click", action);
  return node;
}

function say(text, bad = false) {
  failing = false;
  $("message").textContent = text;
  $("message").classList.toggle("bad", bad);
}

async function api(path, body) {
  let response;
  try {
    response = await fetch(path, body === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  } catch {
    throw new Error("authority-unavailable");
  }
  const data = await response.json().catch(() => ({ error: "authority-unavailable" }));
  if (!response.ok) throw new Error(data.error || "authority-unavailable");
  return data;
}

async function ceremony(kind, data = {}) {
  // Asked first, so that nothing is prepared for a browser that cannot answer.
  if (!window.PublicKeyCredential || !PublicKeyCredential.parseCreationOptionsFromJSON) {
    throw new Error("browser-too-old");
  }
  const { ceremony: id, options } = await api("/api/begin", { ...data, kind });
  const creating = kind === "setup" || kind === "register";
  const credential = creating
    ? await navigator.credentials.create({
        publicKey: PublicKeyCredential.parseCreationOptionsFromJSON(options.publicKey) })
    : await navigator.credentials.get({
        publicKey: PublicKeyCredential.parseRequestOptionsFromJSON(options.publicKey) });
  return api("/api/complete", { ceremony: id, credential: credential.toJSON() });
}

async function act(work, done) {
  if (busy) return;
  busy = true;
  document.querySelectorAll("button:not(#stop)").forEach((b) => { b.disabled = true; });
  say("");
  try {
    await work();
    say(done);
  } catch (error) {
    if (error.name === "NotAllowedError") say("Cancelled. Nothing was changed.", true);
    else if (error.name === "InvalidStateError") say("This device already has a passkey here.", true);
    else say(MESSAGES[error.message] || `Refused (${error.message}).`, true);
  } finally {
    busy = false;
    document.querySelectorAll("button").forEach((b) => { b.disabled = false; });
    shown = "";
    await refresh();
  }
}

function card(request) {
  const node = el("article", undefined, "card");
  node.append(el("h3", request.name), el("p", request.description), el("pre", request.command));
  const details = el("dl");
  const add = (name, value) => details.append(el("dt", name), el("dd", value));
  add("Runs in", request.cwd);
  add("Time limit", `${request.timeout_s} s`);
  if (request.env.length) add("Receives", request.env.join(", "));
  add("Asked at", new Date(request.created * 1000).toLocaleTimeString());
  add("Assistant's reason", request.reason || "None given");
  const buttons = el("div", undefined, "buttons");
  buttons.append(
    button("Approve with a passkey", "", () => act(
      () => ceremony("approve", { request: request.id, digest: request.digest }), "Approved. It can run once.")),
    button("Refuse", "plain", () => act(() => api("/api/refuse", { request: request.id }), "Refused.")),
  );
  node.append(details, buttons);
  return node;
}

function past(request) {
  const node = el("li");
  let text = STATES[request.state];
  if (request.state === "finished") {
    text = OUTCOMES[request.outcome] || (request.exit_code === 0 ? "Finished" : `Failed (exit code ${request.exit_code})`);
  }
  if (request.approved_by) text += ` · approved with ${request.approved_by}`;
  // Without the time and the reason, several requests for the same action look the same.
  const what = el("span");
  const reason = request.reason ? ` · ${request.reason}` : "";
  what.append(el("strong", request.name),
    el("span", ` ${new Date(request.created * 1000).toLocaleTimeString()}${reason}`, "quiet"));
  node.append(what, el("span", text, "quiet"));
  return node;
}

function key(passkey, count) {
  const node = el("li");
  node.append(el("span", `${passkey.label}, added ${new Date(passkey.created * 1000).toLocaleDateString()}`));
  if (count > 1) {
    const remove = button("Remove", "plain", () => act(
      () => ceremony("remove-passkey", { passkey: passkey.id }), "Passkey removed."));
    remove.setAttribute("aria-label", `Remove ${passkey.label}`);
    node.append(remove);
  }
  return node;
}

function draw(state) {
  const ready = state.passkeys.length > 0;
  // Oldest first: a new request must never move the button that is about to be pressed.
  const waiting = state.requests.filter((r) => r.state === "waiting").reverse();
  const others = state.requests.filter((r) => r.state !== "waiting");
  $("stop").hidden = state.stopped;
  $("stopped").hidden = !state.stopped;
  $("resume").hidden = !ready;
  $("setup").hidden = ready;
  $("waiting").hidden = !ready || state.stopped;
  $("recent").hidden = others.length === 0;
  $("keys").hidden = !ready;
  $("nothing").hidden = waiting.length > 0;
  $("requests").replaceChildren(...waiting.map(card));
  $("history").replaceChildren(...others.map(past));
  $("passkeys").replaceChildren(...state.passkeys.map((p) => key(p, state.passkeys.length)));
  document.title = `${waiting.length ? `(${waiting.length}) ` : ""}Approvals · Yesgate`;
}

async function refresh() {
  if (busy) return;
  try {
    const state = await api("/api/state");
    const text = JSON.stringify(state);
    if (busy) return;
    // The service answers again: the sentence that said it did not is over.
    if (failing) say("");
    if (text === shown) return;
    // The last message is about a situation that has changed since.
    if (shown) say("");
    draw(state);
    shown = text;
  } catch (error) {
    shown = "";
    say(MESSAGES[error.message] || `Refused (${error.message}).`, true);
    failing = true;
  }
}

$("setup-form").addEventListener("submit", (event) => {
  event.preventDefault();
  act(() => ceremony("setup", { code: $("setup-code").value, label: $("setup-label").value }), "Passkey registered.");
});
$("add-form").addEventListener("submit", (event) => {
  event.preventDefault();
  act(async () => {
    const { grant } = await ceremony("add-passkey", { label: $("add-label").value });
    await ceremony("register", { grant });
    $("add-label").value = "";
  }, "Passkey added.");
});
$("resume").addEventListener("click", () => act(() => ceremony("resume"), "The stop is lifted."));
// Works even while a passkey window is open.
$("stop").addEventListener("click", async () => {
  try {
    await api("/api/stop", {});
    say("Everything is stopped.");
  } catch (error) {
    say(MESSAGES[error.message] || `Refused (${error.message}).`, true);
  }
  shown = "";
  if (!busy) await refresh();
});
refresh();
setInterval(refresh, 2000);
