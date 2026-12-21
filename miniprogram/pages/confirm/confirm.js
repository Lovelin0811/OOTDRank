const { uploadPhoto, createTask } = require("../../utils/api");
const { MAX_UPLOAD_BYTES } = require("../../utils/config");

function compressPhoto(src) {
  return new Promise((resolve) => {
    if (!wx.compressImage) {
      resolve(src);
      return;
    }
    wx.compressImage({
      src,
      quality: 80,
      success: (res) => resolve(res.tempFilePath || src),
      fail: () => resolve(src),
    });
  });
}

function fileSize(path) {
  return new Promise((resolve) => {
    wx.getFileInfo({
      filePath: path,
      success: (res) => resolve(res.size || 0),
      fail: () => resolve(0),
    });
  });
}

Page({
  data: {
    photoPath: "",
    busy: false,
    progress: 8,
    statusText: "",
    errorMessage: "",
  },

  onShow() {
    const pending = getApp().globalData.pendingPhoto;
    if (!pending || !pending.path) {
      this.setData({
        photoPath: "",
        errorMessage: "还没有选择照片，请返回重选",
      });
      return;
    }
    this.setData({
      photoPath: pending.path,
      errorMessage: "",
    });
  },

  onReselect() {
    if (this.data.busy) {
      return;
    }
    wx.navigateBack({ delta: 1 });
  },

  onStart() {
    if (this.data.busy || !this.data.photoPath) {
      return;
    }
    this.runAnalyze();
  },

  async runAnalyze() {
    const app = getApp();
    const originalPath = this.data.photoPath;
    this.setData({
      busy: true,
      progress: 12,
      statusText: "正在压缩照片",
      errorMessage: "",
    });

    try {
      const compressedPath = await compressPhoto(originalPath);
      const size = await fileSize(compressedPath);
      if (size > MAX_UPLOAD_BYTES) {
        throw new Error("图片超过大小上限，请重选");
      }

      this.setData({ progress: 36, statusText: "正在上传" });
      const uploaded = await uploadPhoto(compressedPath);
      app.globalData.lastLocalPath = originalPath;
      app.globalData.lastUploadId = uploaded.uploadId;

      this.setData({ progress: 72, statusText: "正在提交分析" });
      const task = await createTask(uploaded.uploadId);
      app.globalData.lastTaskId = task.taskId;

      this.setData({ progress: 100, statusText: "已提交，正在打开结果" });
      wx.redirectTo({
        url: "/pages/result/result?taskId=" + encodeURIComponent(task.taskId),
      });
    } catch (err) {
      this.setData({
        busy: false,
        progress: 8,
        statusText: "",
        errorMessage: (err && err.message) || "上传失败，请重试",
      });
    }
  },
});
