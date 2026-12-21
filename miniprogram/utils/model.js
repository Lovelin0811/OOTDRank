const STORAGE_KEY = "ootd_user_model";

function trimText(value) {
  return typeof value === "string" ? value.trim() : "";
}

function normalizeBaseUrl(raw) {
  let url = trimText(raw).replace(/\/+$/, "");
  if (url.toLowerCase().endsWith("/chat/completions")) {
    url = url.slice(0, -"/chat/completions".length).replace(/\/+$/, "");
  }
  return url;
}

function readUserModel() {
  const stored = wx.getStorageSync(STORAGE_KEY);
  if (!stored || typeof stored !== "object") {
    return null;
  }
  const baseUrl = normalizeBaseUrl(stored.baseUrl);
  const apiKey = trimText(stored.apiKey);
  const model = trimText(stored.model);
  if (!baseUrl || !apiKey || !model) {
    return null;
  }
  return { baseUrl, apiKey, model };
}

function isUserModelConfigured() {
  return !!readUserModel();
}

function saveUserModel(input) {
  const baseUrl = normalizeBaseUrl(input && input.baseUrl);
  const apiKey = trimText(input && input.apiKey);
  const model = trimText(input && input.model);
  if (!baseUrl) {
    throw new Error("请填写接口地址");
  }
  if (!/^https:\/\//i.test(baseUrl) && !/^http:\/\//i.test(baseUrl)) {
    throw new Error("接口地址需要以 https:// 开头");
  }
  if (!apiKey) {
    throw new Error("请填写接口密钥");
  }
  if (!model) {
    throw new Error("请填写模型名");
  }
  wx.setStorageSync(STORAGE_KEY, { baseUrl, apiKey, model });
  return { baseUrl, apiKey, model };
}

function clearUserModel() {
  wx.removeStorageSync(STORAGE_KEY);
}

module.exports = {
  readUserModel,
  isUserModelConfigured,
  saveUserModel,
  clearUserModel,
};
