import axios from 'axios';

const API_BASE_URL = '/api/rag';

const ragAxios = axios.create({
  timeout: 90000,  // 90s 容纳 LLM 慢响应
});

let currentController = null;

export const cancelCurrentRequest = () => {
  if (currentController) {
    currentController.abort();
    currentController = null;
  }
};

export const sendRAGQuery = async (userMessage, history = [], options = {}) => {
  cancelCurrentRequest();
  currentController = new AbortController();

  const {
    topK = 5,
    useHybrid = true,
    useRerank = false,
    queryRewrite = true,
    temperature = 0.3,
    maxTokens = 2000,
  } = options;

  try {
    const response = await ragAxios.post(`${API_BASE_URL}/chat`, {
      message: userMessage,
      history: history,
      top_k: topK,
      use_hybrid: useHybrid,
      use_rerank: useRerank,
      query_rewrite: queryRewrite,
      temperature: temperature,
      max_tokens: maxTokens,
    }, {
      signal: currentController.signal
    });

    currentController = null;
    return {
      success: true,
      data: response.data
    };
  } catch (error) {
    currentController = null;

    if (axios.isCancel(error) || error.name === 'CanceledError') {
      return { success: false, error: '请求已取消' };
    }

    if (error.code === 'ECONNABORTED') {
      return { success: false, error: 'RAG服务响应超时，请稍后重试' };
    }

    return {
      success: false,
      error: error.response?.data?.detail || '网络错误，请稍后重试'
    };
  }
};

export const getRAGStatus = async () => {
  try {
    const response = await ragAxios.get(`${API_BASE_URL}/status`);
    return { success: true, data: response.data };
  } catch (error) {
    return { success: false, error: '无法连接RAG服务' };
  }
};

export const postFeedback = async ({ sessionId, messageId, rating, comment }) => {
  try {
    const response = await ragAxios.post(`${API_BASE_URL}/feedback`, {
      session_id: sessionId,
      message_id: messageId,
      rating,
      comment,
    });
    return { success: true, data: response.data };
  } catch (error) {
    return {
      success: false,
      error: error.response?.data?.detail || '反馈提交失败',
    };
  }
};

export const getFeedbackStats = async (days = 7, userId = 'default') => {
  try {
    const response = await ragAxios.get(`${API_BASE_URL}/feedback/stats`, {
      params: { days, user_id: userId },
    });
    return { success: true, data: response.data };
  } catch (error) {
    return { success: false, error: '获取反馈统计失败' };
  }
};

export const getLowRatedQueries = async (limit = 20, userId = 'default') => {
  try {
    const response = await ragAxios.get(`${API_BASE_URL}/feedback/low-rated`, {
      params: { limit, user_id: userId },
    });
    return { success: true, data: response.data };
  } catch (error) {
    return { success: false, error: '获取低分 query 失败' };
  }
};
