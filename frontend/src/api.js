import axios from "axios";

const isViteDevServer =
  typeof window !== "undefined" && window.location.port === "5173";

const api = axios.create({
  baseURL: isViteDevServer ? "http://127.0.0.1:8000" : window.location.origin,
});

export const sendChatMessage = async (message) => {
  const response = await api.post("/api/chat", { message });
  return response.data;
};

export const uploadSalesFile = async (file) => {
  const formData = new FormData();
  formData.append("file", file);

  const response = await api.post("/api/upload-sales", formData, {
    headers: {
      "Content-Type": "multipart/form-data",
    },
  });

  return response.data;
};

export const getIntegrationsStatus = async () => {
  const response = await api.get("/api/integrations/status");
  return response.data;
};

export const searchQuickBooksToolKb = async (query) => {
  const response = await api.get("/api/tool-kb/quickbooks/read/search", {
    params: { q: query },
  });
  return response.data;
};

export const confirmPendingAction = async (actionId, confirm) => {
  const response = await api.post("/api/actions/confirm", {
    action_id: actionId,
    confirm,
  });
  return response.data;
};

export const selectClarificationOption = async (dispatcherTool, args = {}) => {
  const response = await api.post("/api/clarification/select", {
    dispatcher_tool: dispatcherTool,
    args,
  });
  return response.data;
};

export const buildApiUrl = (path) => {
  if (!path) {
    return "";
  }

  if (path.startsWith("http://") || path.startsWith("https://")) {
    return path;
  }

  return `${api.defaults.baseURL}${path}`;
};

export default api;
