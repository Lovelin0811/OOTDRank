const { readUserModel, saveUserModel, clearUserModel } = require("../../utils/model");

Page({
  data: {
    baseUrl: "",
    apiKey: "",
    model: "",
    keySaved: false,
    configured: false,
    errorMessage: "",
    okMessage: "",
  },

  onShow() {
    this.loadStored();
  },

  loadStored() {
    const stored = readUserModel();
    if (!stored) {
      this.setData({
        configured: false,
        keySaved: false,
      });
      return;
    }
    this.setData({
      baseUrl: stored.baseUrl,
      apiKey: "",
      model: stored.model,
      keySaved: true,
      configured: true,
      errorMessage: "",
    });
  },

  onBaseUrl(e) {
    this.setData({ baseUrl: e.detail.value, errorMessage: "", okMessage: "" });
  },

  onApiKey(e) {
    this.setData({ apiKey: e.detail.value, errorMessage: "", okMessage: "" });
  },

  onModel(e) {
    this.setData({ model: e.detail.value, errorMessage: "", okMessage: "" });
  },

  onSave() {
    const stored = readUserModel();
    const apiKey = (this.data.apiKey || "").trim() || (stored && stored.apiKey) || "";
    try {
      saveUserModel({
        baseUrl: this.data.baseUrl,
        apiKey,
        model: this.data.model,
      });
    } catch (err) {
      this.setData({
        errorMessage: (err && err.message) || "保存失败，请检查填写内容",
        okMessage: "",
      });
      return;
    }
    this.setData({
      apiKey: "",
      keySaved: true,
      configured: true,
      errorMessage: "",
      okMessage: "已保存到本机。之后分析会走你配置的模型。",
    });
  },

  onClear() {
    clearUserModel();
    this.setData({
      baseUrl: "",
      apiKey: "",
      model: "",
      keySaved: false,
      configured: false,
      errorMessage: "",
      okMessage: "已清除。之后分析会走服务器上的模型。",
    });
  },
});
