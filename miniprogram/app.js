const { ensureLogin } = require("./utils/api");

App({
  globalData: {
    pendingPhoto: null,
    lastLocalPath: "",
    lastUploadId: "",
    lastTaskId: "",
    loginError: "",
  },

  onLaunch() {
    ensureLogin()
      .then(() => {
        this.globalData.loginError = "";
      })
      .catch((err) => {
        this.globalData.loginError = (err && err.message) || "登录失败，请稍后重试";
      });
  },
});
