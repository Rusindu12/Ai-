const API_BASE = '/api';

export async function apiRequest(
  path: string,
  { method = 'GET', body, token, headers }: { method?: string; body?: any; token?: string; headers?: Record<string, string> } = {},
) {
  const h: Record<string, string> = { ...headers };
  if (body) h['Content-Type'] = 'application/json';
  if (token) h['Authorization'] = `Bearer ${token}`;

  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers: h,
    body: body ? JSON.stringify(body) : undefined,
    credentials: 'include',
  });

  const text = await res.text();
  let data: any = null;
  if (text) {
    try { data = JSON.parse(text); } catch { data = text; }
  }
  if (!res.ok) throw new Error((data?.detail || data?.message || res.statusText) as string);
  return data;
}

export async function uploadFile(
  path: string,
  file: File,
  token: string,
  extra: Record<string, string> = {},
) {
  const form = new FormData();
  form.append('file', file);
  Object.entries(extra).forEach(([k, v]) => form.append(k, v));
  const res = await fetch(`${API_BASE}${path}`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
    body: form,
    credentials: 'include',
  });
  const text = await res.text();
  let data: any = null;
  if (text) {
    try { data = JSON.parse(text); } catch { data = text; }
  }
  if (!res.ok) throw new Error((data?.detail || data?.message || res.statusText) as string);
  return data;
}

export const auth = {
  register: (data: any) => apiRequest('/auth/register', { method: 'POST', body: data }),
  login: (data: any) => apiRequest('/auth/login', { method: 'POST', body: data }),
  me: (token: string) => apiRequest('/auth/me', { token }),
  verifyMFA: (token: string, code: string) => apiRequest('/auth/verify-mfa', { method: 'POST', body: { code }, token }),
  enableMFA: (token: string) => apiRequest('/auth/mfa/enable', { method: 'POST', token }),
  disableMFA: (token: string) => apiRequest('/auth/mfa/disable', { method: 'POST', token }),
};

export const billing = {
  catalog: () => apiRequest('/billing/catalog'),
  checkout: (token: string, body: any) => apiRequest('/billing/checkout', { method: 'POST', body, token }),
  sandboxComplete: (token: string, body: any) => apiRequest('/billing/sandbox/complete-hosted', { method: 'POST', body, token }),
  wallet: (token: string) => apiRequest('/wallet', { token }),
  subscription: (token: string) => apiRequest('/subscription', { token }),
  cancelSubscription: (token: string) => apiRequest('/subscription/cancel', { method: 'POST', token }),
  changePlan: (token: string, body: any) => apiRequest('/subscription/change-plan', { method: 'POST', body, token }),
  payments: (token: string) => apiRequest('/payments', { token }),
  notifications: (token: string) => apiRequest('/notifications', { token }),
};

export const ai = {
  catalog: () => apiRequest('/ai/catalog'),
  chat: (token: string, body: any) => apiRequest('/ai/chat', { method: 'POST', body, token }),
  conversationList: (token: string) => apiRequest('/ai/conversations', { token }),
  conversationGet: (token: string, id: string) => apiRequest(`/ai/conversations/${id}`, { token }),
  conversationDelete: (token: string, id: string) => apiRequest(`/ai/conversations/${id}`, { method: 'DELETE', token }),
  image: (token: string, body: any) => apiRequest('/ai/image', { method: 'POST', body, token }),
  video: (token: string, body: any) => apiRequest('/ai/video', { method: 'POST', body, token }),
  voice: (token: string, body: any) => apiRequest('/ai/voice-assistant', { method: 'POST', body, token }),
  pdf: (token: string, file: File, question: string) => uploadFile('/ai/pdf-assistant', file, token, { question }),
  webSearch: (token: string, body: any) => apiRequest('/ai/web-search', { method: 'POST', body, token }),
  coding: (token: string, body: any) => apiRequest('/ai/coding', { method: 'POST', body, token }),
  multiModel: (token: string, body: any) => apiRequest('/ai/multi-model', { method: 'POST', body, token }),
  imageUnderstanding: (token: string, file: File, question: string) => uploadFile('/ai/image-understanding', file, token, { question }),
  summarize: (token: string, body: any) => apiRequest('/ai/summarize', { method: 'POST', body, token }),
  translate: (token: string, body: any) => apiRequest('/ai/translate', { method: 'POST', body, token }),
  document: (token: string, body: any) => apiRequest('/ai/document', { method: 'POST', body, token }),
  tts: (token: string, body: any) => apiRequest('/ai/text-to-speech', { method: 'POST', body, token }),
  stt: (token: string, file: File, lang?: string) => uploadFile('/ai/speech-to-text', file, token, lang ? { language_hint: lang } : {}),
  fileAnalysis: (token: string, file: File) => uploadFile('/ai/file-analysis', file, token),
  research: (token: string, body: any) => apiRequest('/ai/research', { method: 'POST', body, token }),
  assets: (token: string) => apiRequest('/assets', { token }),
  usage: (token: string) => apiRequest('/ai/usage', { token }),
};

export const admin = {
  dashboard: (token: string) => apiRequest('/admin/finance/dashboard', { token }),
  financeTransactions: (token: string, params?: any) => apiRequest('/admin/finance/transactions', { token, headers: params ? { 'X-Params': JSON.stringify(params) } : {} }),
  ledger: (token: string) => apiRequest('/admin/finance/ledger', { token }),
  expenses: (token: string) => apiRequest('/admin/finance/expenses', { token }),
  aiUsage: (token: string) => apiRequest('/admin/finance/ai-usage', { token }),
  users: (token: string) => apiRequest('/admin/users', { token }),
  plans: (token: string) => apiRequest('/admin/plans', { token }),
  aiProviders: (token: string) => apiRequest('/admin/ai/providers', { token }),
  systemStatus: (token: string) => apiRequest('/admin/system/status', { token }),
};
