import React, { useState, useEffect, useCallback } from 'react';
import { Activity } from 'lucide-react';
import Header from './components/Header';
import ChatWindow from './components/ChatWindow';
import ChatInput from './components/ChatInput';
import AgentActivity from './components/AgentActivity';
import {
  checkBackendHealth,
  pollQuestionJob,
  startAsyncQuestion,
} from './services/api';

const STORAGE_MESSAGES_KEY = 'oncoagent_messages_v1';
const STORAGE_PENDING_JOB_KEY = 'oncoagent_pending_job_v1';

function loadSavedMessages() {
  try {
    const raw = localStorage.getItem(STORAGE_MESSAGES_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function loadPendingJob() {
  try {
    const raw = localStorage.getItem(STORAGE_PENDING_JOB_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

/**
 * Main Application Component for OncoAgent AI.
 */
export default function App() {
  const [messages, setMessages] = useState(loadSavedMessages);
  const [isLoading, setIsLoading] = useState(() => Boolean(loadPendingJob()?.jobId));
  const [error, setError] = useState(null);
  const [lastQuestion, setLastQuestion] = useState(() => loadPendingJob()?.question || '');
  const [systemMode, setSystemMode] = useState('mock'); // 'mock' | 'live' | 'offline'
  const [isPanelOpen, setIsPanelOpen] = useState(() => window.innerWidth > 960);
  const [selectedMessage, setSelectedMessage] = useState(() => {
    const saved = loadSavedMessages();
    for (let i = saved.length - 1; i >= 0; i -= 1) {
      if (saved[i]?.role === 'assistant') return saved[i];
    }
    return null;
  });

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_MESSAGES_KEY, JSON.stringify(messages));
    } catch {
      // ignore storage quota errors
    }
  }, [messages]);

  const appendAssistantResponse = useCallback((response, fallbackQuestion) => {
    const assistantMessage = {
      id: `assistant-${Date.now()}`,
      role: 'assistant',
      question: response.question || fallbackQuestion,
      answer: response.answer,
      research_currentness: response.research_currentness || '',
      research_uncertainties: response.research_uncertainties || [],
      verification_status: response.verification_status || 'UNKNOWN',
      sources: response.sources || [],
      agents_used: response.agents_used || [],
      verification_attempts: response.verification_attempts || 1,
      mode: response.mode || 'live',
      route: response.route || {},
      timestamp: new Date().toISOString(),
    };

    setMessages((prev) => [...prev, assistantMessage]);
    setSelectedMessage(assistantMessage);

    if (response.mode) {
      setSystemMode(response.mode);
    }
  }, []);

  // Check backend health and resume any in-flight job after page refresh.
  useEffect(() => {
    let cancelled = false;

    async function init() {
      const health = await checkBackendHealth();
      if (!cancelled) {
        setSystemMode(health.online ? health.mode || 'mock' : 'offline');
      }

      const pending = loadPendingJob();
      if (!pending?.jobId) return;

      try {
        const response = await pollQuestionJob(pending.jobId);
        if (cancelled) return;
        localStorage.removeItem(STORAGE_PENDING_JOB_KEY);
        appendAssistantResponse(response, pending.question);
      } catch (err) {
        if (cancelled) return;
        localStorage.removeItem(STORAGE_PENDING_JOB_KEY);
        if (err.status !== 404) {
          setError(err);
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false);
        }
      }
    }

    init();
    return () => {
      cancelled = true;
    };
  }, [appendAssistantResponse]);

  /**
   * Submit question to the multi-agent backend.
   */
  const handleSendMessage = useCallback(
    async (questionText) => {
      const question = questionText.trim();
      if (!question || isLoading) return;

      const userMsgId = `user-${Date.now()}`;
      const userMessage = {
        id: userMsgId,
        role: 'user',
        question: question,
        content: question,
        timestamp: new Date().toISOString(),
      };

      setMessages((prev) => [...prev, userMessage]);
      setLastQuestion(question);
      setError(null);
      setIsLoading(true);

      // Open the inspector panel when a query starts (on desktop)
      if (window.innerWidth > 960) {
        setIsPanelOpen(true);
      }

      try {
        const started = await startAsyncQuestion(question);
        localStorage.setItem(
          STORAGE_PENDING_JOB_KEY,
          JSON.stringify({ jobId: started.job_id, question })
        );
        const response = await pollQuestionJob(started.job_id);
        localStorage.removeItem(STORAGE_PENDING_JOB_KEY);
        appendAssistantResponse(response, question);
      } catch (err) {
        localStorage.removeItem(STORAGE_PENDING_JOB_KEY);
        console.error('Error in multi-agent pipeline:', err);
        setError(err);
      } finally {
        setIsLoading(false);
      }
    },
    [appendAssistantResponse, isLoading]
  );

  const handleRetry = () => {
    if (lastQuestion) handleSendMessage(lastQuestion);
  };

  const handleClearChat = () => {
    setMessages([]);
    setSelectedMessage(null);
    setError(null);
    setLastQuestion('');
    setIsLoading(false);
    localStorage.removeItem(STORAGE_MESSAGES_KEY);
    localStorage.removeItem(STORAGE_PENDING_JOB_KEY);
  };

  const handleInspectMessage = (msg) => {
    setSelectedMessage(msg);
    setIsPanelOpen(true);
  };

  const handleClosePanel = () => setIsPanelOpen(false);
  const handleTogglePanel = () => setIsPanelOpen((prev) => !prev);

  return (
    <div className="app-container">
      {/* Top Header */}
      <Header
        mode={systemMode}
        isPanelOpen={isPanelOpen}
        onTogglePanel={handleTogglePanel}
        onClearChat={handleClearChat}
        messageCount={messages.length}
      />

      {/* Main Workspace */}
      <main className="main-layout">
        {/* Central Chat Stream & Input */}
        <section className="chat-section">
          <ChatWindow
            messages={messages}
            isLoading={isLoading}
            error={error}
            onRetry={handleRetry}
            onSelectPrompt={handleSendMessage}
            onInspectMessage={handleInspectMessage}
            selectedMessage={selectedMessage}
          />

          <ChatInput
            onSend={handleSendMessage}
            isLoading={isLoading}
            mode={systemMode}
          />
        </section>

        {/* Right-Side Agent Activity & Evidence Panel */}
        <AgentActivity
          isOpen={isPanelOpen}
          onClose={handleClosePanel}
          selectedMessage={selectedMessage}
          isLoading={isLoading}
        />

        {/* Mobile backdrop overlay — visible via CSS media query on small screens */}
        {isPanelOpen && (
          <div
            className="mobile-panel-backdrop"
            onClick={handleClosePanel}
          />
        )}
      </main>

      {/* Mobile FAB — opens inspector on small screens */}
      <button
        className="mobile-agent-fab"
        onClick={handleTogglePanel}
        aria-label="Toggle Agent Inspector"
      >
        <Activity size={15} />
        <span>Inspector</span>
      </button>
    </div>
  );
}
