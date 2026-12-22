const { checkHealth } = require("../../utils/api");
const { MAX_UPLOAD_BYTES } = require("../../utils/config");
const { isUserModelConfigured } = require("../../utils/model");

function failText(err) {
  const msg = (err && err.errMsg) || "";
  if (msg.indexOf("cancel") >= 0) {
    return "";
  }
  if (
    msg.indexOf("auth deny") >= 0 ||
    msg.indexOf("authorize") >= 0 ||
    msg.indexOf("privacy") >= 0 ||
    msg.indexOf("permission") >= 0
  ) {
    return "未获得相册或相机权限，无法选图。可在设置中允许后重试。";
  }
  return "选图失败，请重试";
}

Page({
  data: {
    healthError: "",
    errorMessage: "",
    modelConfigured: false,
  },

  onShareAppMessage() {
    return {
      title: "OOTD 穿搭评分，AI 帮你看看今天穿得怎么样",
      path: "/pages/index/index",
    };
  },

  onShow() {
    this.refreshHealth();
    this.setData({ modelConfigured: isUserModelConfigured() });
  },

  onOpenSettings() {
    wx.navigateTo({ url: "/pages/settings/settings" });
  },

  refreshHealth() {
    checkHealth()
      .then(() => {
        this.setData({ healthError: "" });
      })
      .catch(() => {
        this.setData({
          healthError: "服务暂时不可用，请稍后重试",
        });
      });
  },

  onTakePhoto() {
    this.choose(["camera"]);
  },

  onPickAlbum() {
    this.choose(["album"]);
  },

  choose(sourceType) {
    this.setData({ errorMessage: "" });
    wx.chooseMedia({
      count: 1,
      mediaType: ["image"],
      sourceType,
      sizeType: ["compressed"],
      camera: "back",
      success: (res) => {
        const file = res.tempFiles && res.tempFiles[0];
        if (!file || !file.tempFilePath) {
          this.setData({ errorMessage: "没有选到图片，请重试" });
          return;
        }
        if (file.size && file.size > MAX_UPLOAD_BYTES) {
          this.setData({ errorMessage: "图片超过大小上限，请重选" });
          return;
        }
        const app = getApp();
        app.globalData.pendingPhoto = {
          path: file.tempFilePath,
          size: file.size || 0,
        };
        wx.navigateTo({ url: "/pages/confirm/confirm" });
      },
      fail: (err) => {
        const text = failText(err);
        if (text) {
          this.setData({ errorMessage: text });
        }
      },
    });
  },
});
