/**
 * API Service for interacting with the Cancer Multi-Agent Backend
 */

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '');

async function parseErrorResponse(response) {
  let errorMessage = `Server error (${response.status})`;
  try {
    const errorData = await response.json();
    if (errorData?.detail) {
      errorMessage = typeof errorData.detail === 'string'
        ? errorData.detail
        : JSON.stringify(errorData.detail);
    }
  } catch {
    // use default error message
  }
  return errorMessage;
}

/**
 * Start a background multi-agent job so long live runs never hit HTTP/proxy timeouts.
 */
export async function startAsyncQuestion(question) {
  const trimmed = question.trim();
  if (!trimmed) {
    throw new Error('Question cannot be empty.');
  }

  try {
    const response = await fetch(`${API_BASE}/ask_async`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
      },
      body: JSON.stringify({ question: trimmed }),
    });

    if (!response.ok) {
      const err = new Error(await parseErrorResponse(response));
      err.status = response.status;
      throw err;
    }

    return await response.json();
  } catch (error) {
    if (error.name === 'TypeError' && error.message.includes('fetch')) {
      throw new Error('Unable to connect to the backend server (127.0.0.1:8000). Please ensure the FastAPI server is running.');
    }
    throw error;
  }
}

/**
 * Poll a background job started via startAsyncQuestion.
 */
export async function getQuestionStatus(jobId) {
  try {
    const response = await fetch(`${API_BASE}/ask_status/${encodeURIComponent(jobId)}`, {
      method: 'GET',
      headers: { 'Accept': 'application/json' },
    });

    if (!response.ok) {
      const err = new Error(await parseErrorResponse(response));
      err.status = response.status;
      throw err;
    }

    return await response.json();
  } catch (error) {
    if (error.name === 'TypeError' && error.message.includes('fetch')) {
      throw new Error('Unable to connect to the backend server (127.0.0.1:8000). Please ensure the FastAPI server is running.');
    }
    throw error;
  }
}

export async function pollQuestionJob(jobId, { intervalMs = 2000 } = {}) {
  while (true) {
    const statusData = await getQuestionStatus(jobId);
    if (statusData.status === 'done') {
      return statusData;
    }
    if (statusData.status === 'error') {
      throw new Error(statusData.error || 'Workflow execution failed.');
    }
    await new Promise((resolve) => setTimeout(resolve, intervalMs));
  }
}

/**
 * Send a question to the multi-agent backend pipeline.
 * Uses background jobs + polling by default and falls back to /ask if needed.
 *
 * @param {string} question - The user's query
 * @returns {Promise<{
 *   question: string,
 *   answer: string,
 *   verification_status: "PASS" | "FAIL" | "UNKNOWN" | string,
 *   sources: Array<{ title?: string, document?: string, page_start?: number, page_end?: number, source_year?: number, source_category?: string, snippet?: string, url?: string }>,
 *   agents_used: string[],
 *   verification_attempts: number,
 *   mode: "mock" | "live" | string,
 *   route?: Record<string, any>
 * }>}
 */
export async function askQuestion(question) {
  const trimmed = question.trim();
  if (!trimmed) {
    throw new Error('Question cannot be empty.');
  }

  try {
    const started = await startAsyncQuestion(trimmed);
    return await pollQuestionJob(started.job_id);
  } catch (error) {
    if (error.status !== 404) {
      throw error;
    }
  }

  const payload = { question: trimmed };

  try {
    const response = await fetch(`${API_BASE}/ask`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
      },
      body: JSON.stringify(payload),
    });

    if (!response.ok) {
      throw new Error(await parseErrorResponse(response));
    }

    const data = await response.json();
    return data;
  } catch (error) {
    // If proxy failed or connection refused
    if (error.name === 'TypeError' && error.message.includes('fetch')) {
      throw new Error('Unable to connect to the backend server (127.0.0.1:8000). Please ensure the FastAPI server is running.');
    }
    throw error;
  }
}

/**
 * Check the health and mode of the backend service.
 */
export async function checkBackendHealth() {
  try {
    const response = await fetch(`${API_BASE}/health`, {
      method: 'GET',
      headers: { 'Accept': 'application/json' },
    });
    if (response.ok) {
      const data = await response.json();
      return {
        online: true,
        mode: data.mode || 'unknown',
        status: data.status || 'ok',
      };
    }
    return { online: false, mode: 'offline', status: 'error' };
  } catch {
    return { online: false, mode: 'offline', status: 'unreachable' };
  }
}
