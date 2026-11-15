import React, { createContext, useContext, useState, useCallback } from 'react';

interface LiveAnnouncerContextValue {
  announcePolite: (message: string) => void;
  announceAssertive: (message: string) => void;
}

const LiveAnnouncerContext = createContext<LiveAnnouncerContextValue | null>(null);

export const LiveAnnouncerProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [politeMessage, setPoliteMessage] = useState('');
  const [assertiveMessage, setAssertiveMessage] = useState('');

  const announcePolite = useCallback((msg: string) => {
    setPoliteMessage('');
    setTimeout(() => setPoliteMessage(msg), 50);
  }, []);

  const announceAssertive = useCallback((msg: string) => {
    setAssertiveMessage('');
    setTimeout(() => setAssertiveMessage(msg), 50);
  }, []);

  return (
    <LiveAnnouncerContext.Provider value={{ announcePolite, announceAssertive }}>
      {children}
      {/* Off-screen live regions */}
      <div
        className="sr-only"
        aria-live="polite"
        aria-atomic="true"
      >
        {politeMessage}
      </div>
      <div
        className="sr-only"
        aria-live="assertive"
        aria-atomic="true"
      >
        {assertiveMessage}
      </div>
    </LiveAnnouncerContext.Provider>
  );
};

export function useLiveAnnouncer(): LiveAnnouncerContextValue {
  const ctx = useContext(LiveAnnouncerContext);
  if (!ctx) {
    throw new Error('useLiveAnnouncer must be used within a LiveAnnouncerProvider');
  }
  return ctx;
}
