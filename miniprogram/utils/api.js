const { API_BASE } = require("./config");
const { readUserModel } = require("./model");

const TOKEN_KEY = "ootd_token";
const TOKEN_EXPIRES_KEY = "ootd_token_expires_at";

let loginPromise = null;

function parseBody(raw) {
  if (raw == null || raw === "") {
    return {};
  }
  if (typeof raw === "object") {
    return raw;
  }
  try {
    return JSON.parse(raw);
  } catch (err) {
    return { errorMessage: "服务器返回无法解析" };
  }
}

function userMessage(payload, fallback) {
  if (payload && typeof payload.errorMessage === "string" && payload.errorMessage) {
    return payload.errorMessage;
  }
  return fallback;
}

function networkHint(err) {
  const msg = (err && (err.errMsg || err.message)) || "";
  if (msg.indexOf("fail") >= 0 || msg.indexOf("timeout") >= 0) {
    return "连不上后端。请确认电脑已监听 0.0.0.0:3399，手机与电脑在同一 Wi-Fi，并已关闭域名与 HTTPS 校验。";
  }
  return "网络请求失败，请稍后重试";
}

function readStoredToken() {
  const token = wx.getStorageSync(TOKEN_KEY);
  const expiresAt = Number(wx.getStorageSync(TOKEN_EXPIRES_KEY) || 0);
  if (token && expiresAt && Date.now() < expiresAt - 60000) {
    return token;
  }
  return "";
}

function saveToken(token, expiresIn) {
  const ttlMs = Math.max(60, Number(expiresIn) || 7200) * 1000;
  wx.setStorageSync(TOKEN_KEY, token);
  wx.setStorageSync(TOKEN_EXPIRES_KEY, Date.now() + ttlMs);
}

function clearToken() {
  wx.removeStorageSync(TOKEN_KEY);
  wx.removeStorageSync(TOKEN_EXPIRES_KEY);
}

function requestJson({ url, method, data, timeout, header, skipAuth }) {
  return new Promise((resolve, reject) => {
    wx.request({
      url,
      method: method || "GET",
      data,
      timeout: timeout || 20000,
      header: Object.assign(
        {
          "content-type": "application/json",
        },
        header || {}
      ),
      success(res) {
        const body = parseBody(res.data);
        resolve({ statusCode: res.statusCode, body });
      },
      fail(err) {
        reject(new Error(networkHint(err)));
      },
    });
  }).then((result) => {
    if (!skipAuth && result.statusCode === 401) {
      clearToken();
    }
    return result;
  });
}

function loginWithWeChat() {
  return new Promise((resolve, reject) => {
    wx.login({
      success(res) {
        if (!res || !res.code) {
          reject(new Error("微信登录失败，请重试"));
          return;
        }
        requestJson({
          url: API_BASE + "/api/v1/auth/login",
          method: "POST",
          data: { code: res.code },
          timeout: 15000,
          skipAuth: true,
        })
          .then(({ statusCode, body }) => {
            if (statusCode === 200 && body && body.token) {
              saveToken(body.token, body.expiresIn);
              resolve(body.token);
              return;
            }
            reject(new Error(userMessage(body, "登录失败，请稍后重试")));
          })
          .catch(reject);
      },
      fail() {
        reject(new Error("微信登录失败，请重试"));
      },
    });
  });
}

function ensureLogin() {
  const existing = readStoredToken();
  if (existing) {
    return Promise.resolve(existing);
  }
  if (!loginPromise) {
    loginPromise = loginWithWeChat().finally(() => {
      loginPromise = null;
    });
  }
  return loginPromise;
}

function withAuth(run, retried) {
  return ensureLogin().then((token) =>
    run(token).then((result) => {
      if (!retried && result && result.statusCode === 401) {
        clearToken();
        return withAuth(run, true);
      }
      return result;
    })
  );
}

function checkHealth() {
  return requestJson({
    url: API_BASE + "/api/v1/health",
    method: "GET",
    timeout: 8000,
    skipAuth: true,
  }).then(({ statusCode, body }) => {
    if (statusCode === 200 && body && body.ok === true) {
      return true;
    }
    throw new Error("服务暂时不可用，请稍后重试");
  });
}

function uploadPhoto(filePath) {
  return withAuth(
    (token) =>
      new Promise((resolve, reject) => {
        wx.uploadFile({
          url: API_BASE + "/api/v1/uploads",
          filePath,
          name: "file",
          timeout: 60000,
          header: {
            Authorization: "Bearer " + token,
          },
          success(res) {
            const body = parseBody(res.data);
            resolve({ statusCode: res.statusCode, body });
          },
          fail(err) {
            reject(new Error(networkHint(err)));
          },
        });
      })
  ).then(({ statusCode, body }) => {
    if (statusCode === 201 && body.uploadId) {
      return body;
    }
    throw new Error(userMessage(body, "上传失败，请重试"));
  });
}

function createTask(uploadId) {
  const data = { uploadId };
  const userModel = readUserModel();
  if (userModel) {
    data.modelApi = {
      baseUrl: userModel.baseUrl,
      apiKey: userModel.apiKey,
      model: userModel.model,
    };
  }
  return withAuth((token) =>
    requestJson({
      url: API_BASE + "/api/v1/tasks",
      method: "POST",
      data,
      timeout: 20000,
      header: {
        Authorization: "Bearer " + token,
      },
    })
  ).then(({ statusCode, body }) => {
    if ((statusCode === 202 || statusCode === 200) && body.taskId) {
      return body;
    }
    throw new Error(userMessage(body, "提交分析失败，请稍后重试"));
  });
}

function getTask(taskId) {
  return withAuth((token) =>
    requestJson({
      url: API_BASE + "/api/v1/tasks/" + encodeURIComponent(taskId),
      method: "GET",
      timeout: 15000,
      header: {
        Authorization: "Bearer " + token,
      },
    })
  ).then(({ statusCode, body }) => {
    if (statusCode === 200 && body.taskId) {
      return body;
    }
    throw new Error(userMessage(body, "查询结果失败，请稍后重试"));
  });
}

module.exports = {
  checkHealth,
  ensureLogin,
  uploadPhoto,
  createTask,
  getTask,
};
