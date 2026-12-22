const { getTask, createTask } = require("../../utils/api");
const { POLL_INTERVAL_MS, POLL_TIMEOUT_MS } = require("../../utils/config");

const TERMINAL = {
  succeeded: true,
  failed: true,
  undetermined: true,
  rejected: true,
};

const CONFIDENCE_TEXT = {
  high: "较高",
  medium: "中等",
  low: "偏低",
};

function failCopy(status, errorMessage) {
  if (status === "undetermined") {
    return {
      title: "看不清穿搭",
      message: errorMessage || "照片里看不清穿搭，请尽量全身、光线正常后重拍",
      hint: "请重拍一张主体完整、光线正常的照片。",
      canRetry: true,
    };
  }
  if (status === "rejected") {
    return {
      title: "未通过",
      message: errorMessage || "这张图片暂时无法分析",
      hint: "请换一张照片后再试。",
      canRetry: false,
    };
  }
  return {
    title: "分析失败",
    message: errorMessage || "分析失败，请稍后重试",
    hint: "可以重试，或重新选一张图。",
    canRetry: true,
  };
}

Page({
  data: {
    phase: "waiting",
    photoPath: "",
    waitText: "已提交，正在排队",
    score: "",
    scoreLabel: "",
    summary: "",
    dimensions: [],
    outfitItems: [],
    highlights: [],
    suggestions: [],
    occasion: "",
    confidence: "",
    confidenceText: "",
    disclaimer: "",
    createdAt: "",
    failTitle: "",
    failHint: "",
    errorMessage: "",
    canRetry: false,
    retrying: false,
  },

  onShareAppMessage() {
    const score = this.data.score;
    const title = this.data.phase === "succeeded" && score
      ? `我的今日穿搭得了 ${score} 分，你也来测测`
      : "OOTD 穿搭评分，AI 帮你看看今天穿得怎么样";
    return {
      title,
      path: "/pages/index/index",
    };
  },

  onLoad(query) {
    const app = getApp();
    this.taskId = (query && query.taskId) || app.globalData.lastTaskId || "";
    this.uploadId = app.globalData.lastUploadId || "";
    this.startedAt = Date.now();
    this.timer = null;
    this.hidden = false;
    this.setData({
      photoPath: app.globalData.lastLocalPath || "",
    });
    if (!this.taskId) {
      this.showFail("failed", "没有找到分析任务，请重新选图", false);
      return;
    }
    this.poll();
  },

  onShow() {
    this.hidden = false;
    if (this.data.phase === "waiting" && this.taskId && !this.timer) {
      this.poll();
    }
  },

  onHide() {
    this.hidden = true;
    this.stopPoll();
  },

  onUnload() {
    this.stopPoll();
  },

  stopPoll() {
    if (this.timer) {
      clearTimeout(this.timer);
      this.timer = null;
    }
  },

  poll() {
    this.stopPoll();
    if (this.hidden) {
      return;
    }
    if (Date.now() - this.startedAt > POLL_TIMEOUT_MS) {
      this.showFail("failed", "分析等待超时，请稍后重试", true);
      return;
    }
    getTask(this.taskId)
      .then((task) => {
        if (task.uploadId) {
          this.uploadId = task.uploadId;
        }
        if (!this.data.photoPath && task.imageUrl) {
          this.setData({ photoPath: task.imageUrl });
        }
        if (task.status === "queued") {
          this.setData({ waitText: "已提交，正在排队" });
        } else if (task.status === "analyzing") {
          this.setData({ waitText: "正在看图并生成参考分" });
        }
        if (TERMINAL[task.status]) {
          this.applyTerminal(task);
          return;
        }
        this.timer = setTimeout(() => this.poll(), POLL_INTERVAL_MS);
      })
      .catch((err) => {
        this.showFail("failed", (err && err.message) || "查询结果失败，请稍后重试", true);
      });
  },

  applyTerminal(task) {
    this.stopPoll();
    if (task.status === "succeeded") {
      this.setData({
        phase: "succeeded",
        score: task.score,
        scoreLabel: task.scoreLabel || "",
        summary: task.summary || "",
        dimensions: task.dimensions || [],
        outfitItems: task.outfitItems || [],
        highlights: task.highlights || [],
        suggestions: task.suggestions || [],
        occasion: task.occasion || "",
        confidence: task.confidence || "",
        confidenceText: CONFIDENCE_TEXT[task.confidence] || "",
        disclaimer: task.disclaimer || "评分由模型根据照片生成，仅供穿搭参考。",
        createdAt: task.createdAt || "",
        canRetry: false,
        retrying: false,
      });
      return;
    }
    const copy = failCopy(task.status, task.errorMessage);
    this.showFail(task.status, copy.message, copy.canRetry, copy.title, copy.hint);
  },

  showFail(status, message, canRetry, title, hint) {
    this.stopPoll();
    const copy = failCopy(status, message);
    this.setData({
      phase: "failed",
      failTitle: title || copy.title,
      failHint: hint || copy.hint,
      errorMessage: message || copy.message,
      canRetry: !!canRetry,
      retrying: false,
    });
  },

  onRetry() {
    if (this.data.retrying || !this.uploadId) {
      if (!this.uploadId) {
        this.setData({ errorMessage: "没有可重试的照片，请重新选图" });
      }
      return;
    }
    this.setData({
      retrying: true,
      phase: "waiting",
      waitText: "正在重新提交分析",
      errorMessage: "",
    });
    createTask(this.uploadId)
      .then((task) => {
        this.taskId = task.taskId;
        getApp().globalData.lastTaskId = task.taskId;
        this.startedAt = Date.now();
        this.setData({ retrying: false });
        this.poll();
      })
      .catch((err) => {
        this.showFail("failed", (err && err.message) || "提交分析失败，请稍后重试", true);
      });
  },

  onAgain() {
    wx.reLaunch({ url: "/pages/index/index" });
  },
});
