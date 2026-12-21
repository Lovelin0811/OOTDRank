/** Default local backend. Override in config.local.js, which is not committed. */
let API_BASE = "http://127.0.0.1:3399";

try {
  const local = require("./config.local");
  if (local && typeof local.API_BASE === "string" && local.API_BASE.trim()) {
    API_BASE = local.API_BASE.trim().replace(/\/$/, "");
  }
} catch (err) {
  // Optional local override is absent in a clean checkout.
}

/** Match backend MAX_UPLOAD_BYTES default (10 MiB). */
const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;

const POLL_INTERVAL_MS = 1500;
const POLL_TIMEOUT_MS = 180000;

module.exports = {
  API_BASE,
  MAX_UPLOAD_BYTES,
  POLL_INTERVAL_MS,
  POLL_TIMEOUT_MS,
};
