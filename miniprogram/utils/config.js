/** Local backend. Change only for this machine's debug session. */
const API_BASE = "https://example.invalid/ootd";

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
