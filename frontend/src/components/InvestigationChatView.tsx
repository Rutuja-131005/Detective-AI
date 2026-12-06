import React, { useEffect, useMemo, useState } from 'react';
import type { WorkspaceDataMode } from '../hooks/useInvestigationWorkspace';
import { backendApi } from '../services/backendApi';
import { investigationApi } from '../services/investigationApi';
import type { ToastNotice } from '../types/api';
import type { ChatTurn, InvestigationCase, ScreenId } from '../types/investigation';
import { EmptyStatePanel, ErrorBanner, PendingAnalysisBadge } from './StatusFeedback';

interface InvestigationChatViewProps {
  activeCase: InvestigationCase;
  dataMode?: WorkspaceDataMode;
  onAddChatTurns: (userTurn: ChatTurn, assistantTurn: ChatTurn) => void;
  onNotify?: (notice: Omit<ToastNotice, 'id'>) => void;
  onNavigate: (screen: ScreenId, options?: { evidenceId?: string }) => void;
}

export const InvestigationChatView: React.FC<InvestigationChatViewProps> = ({
  activeCase,
  dataMode = 'live',
  onAddChatTurns,
  onNotify,
  onNavigate,
}) => {
  const [question, setQuestion] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [turns, setTurns] = useState<ChatTurn[]>(activeCase.chatHistory);

  useEffect(() => {
    if (dataMode === 'demo') {
      setTurns(activeCase.chatHistory);
      return;
    }

    let cancelled = false;
    backendApi
      .listInvestigations(activeCase.id, { page: 1, page_size: 10 })
      .then(async (res) => {
        if (cancelled) return;
        const activeSession = res.items[0];
        if (!activeSession) {
          setSessionId(null);
          setTurns([]);
          return;
        }
        setSessionId(activeSession.id);
        const ansRes = await backendApi.getInvestigationAnswers(activeCase.id, activeSession.id, {
          page: 1,
          page_size: 50,
        });
        if (cancelled) return;
        const mappedTurns: ChatTurn[] = [];
        ansRes.items.forEach((qa) => {
          mappedTurns.push({
            id: `${qa.id}-U`,
            role: 'user',
            author: 'Investigator',
            question: qa.question_text,
            timestamp: qa.created_at,
          });
          mappedTurns.push({
            id: `${qa.id}-A`,
            role: 'assistant',
            author: qa.answer_status === 'PENDING_AI_ENGINE' ? 'AI Engine (Pending)' : 'AI Detective (Grounded RAG)',
            verifiedFacts:
              [qa.verified_observations, qa.extracted_claims_summary].filter(Boolean).join('\n\n') ||
              `Status: ${qa.answer_status}. Question recorded; waiting for real AI investigation engine synthesis.`,
            assumptionsAndGaps:
              [qa.assumptions, qa.hypotheses].filter(Boolean).join('\n\n') ||
              'Pending AI engine epistemic analysis.',
            speculation: qa.speculation || 'None generated.',
            citedIds: qa.cited_evidence_ids || [],
            timestamp: qa.created_at,
          });
        });
        setTurns(mappedTurns);
      })
      .catch(() => {
        if (!cancelled) setTurns([]);
      });

    return () => {
      cancelled = true;
    };
  }, [activeCase.id, activeCase.chatHistory, dataMode]);

  const retrievedSources = useMemo(() => {
    const ids = new Set<string>();
    turns.forEach((turn) => {
      turn.citedIds?.forEach((id) => ids.add(id));
    });
    const list = Array.from(ids)
      .map((id) => activeCase.evidence.find((e) => e.id === id))
      .filter((doc): doc is NonNullable<typeof doc> => Boolean(doc));
    return list.length > 0 ? list : activeCase.evidence.slice(0, 2);
  }, [turns, activeCase.evidence]);

  const renderTextWithCitations = (text: string) => {
    const parts = text.split(/(\[EV-[A-Za-z0-9_-]+\])/g);
    return parts.map((part, idx) => {
      const match = part.match(/^\[(EV-[A-Za-z0-9_-]+)\]$/);
      if (match) {
        const evId = match[1];
        return (
          <button
            key={idx}
            type="button"
            onClick={() => onNavigate('evidence-explorer', { evidenceId: evId })}
            className="font-mono text-mono-sm text-light-primary dark:text-dark-primary hover:underline mx-0.5"
          >
            [{evId}]
          </button>
        );
      }
      return <React.Fragment key={idx}>{part}</React.Fragment>;
    });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed || isLoading) return;

    setIsLoading(true);
    setErrorMsg(null);

    try {
      if (dataMode === 'live') {
        let targetSessionId = sessionId;
        if (!targetSessionId) {
          const started = await backendApi.startInvestigation(activeCase.id, {
            title: `${activeCase.id} Interactive Inquiry`,
            session_type: 'Interactive_QA',
          });
          targetSessionId = started.id;
          setSessionId(targetSessionId);
        }
        const submitted = await backendApi.submitQuestion(activeCase.id, targetSessionId, trimmed);
        const now = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
        const userTurn: ChatTurn = {
          id: `${submitted.qa.id}-U`,
          role: 'user',
          author: 'Investigator',
          question: trimmed,
          timestamp: now,
        };
        const assistantTurn: ChatTurn = {
          id: `${submitted.qa.id}-A`,
          role: 'assistant',
          author:
            submitted.answer_status === 'COMPLETED' || submitted.answer_status === 'INSUFFICIENT_EVIDENCE'
              ? 'AI Detective (Grounded RAG)'
              : 'AI Engine (Pending)',
          verifiedFacts:
            [submitted.qa.verified_observations, submitted.qa.extracted_claims_summary]
              .filter(Boolean)
              .join('\n\n') ||
            `Status: ${submitted.answer_status}. ${submitted.message}`,
          assumptionsAndGaps:
            [submitted.qa.assumptions, submitted.qa.hypotheses]
              .filter(Boolean)
              .join('\n\n') || 'Pending real AI investigation engine execution.',
          speculation: submitted.qa.speculation || 'None generated.',
          citedIds: submitted.qa.cited_evidence_ids || [],
          timestamp: now,
        };
        setTurns((prev) => [...prev, userTurn, assistantTurn]);
        onAddChatTurns(userTurn, assistantTurn);
        setQuestion('');
        onNotify?.({
          tone: 'info',
          title: 'Question Submitted',
          message: `Recorded in session ${targetSessionId} (${submitted.ai_engine_status}).`,
        });
        return;
      }

      const data = await investigationApi.askInvestigationChat(activeCase, trimmed);

      const now = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
      const userTurn: ChatTurn = {
        id: `MSG-${Date.now()}-U`,
        role: 'user',
        author: 'Dr. Elena Vance',
        question: trimmed,
        timestamp: now,
      };
      const assistantTurn: ChatTurn = {
        id: `MSG-${Date.now()}-A`,
        role: 'assistant',
        author: 'AI Detective',
        verifiedFacts: data.verifiedFacts || 'No directly verified evidence facts returned.',
        assumptionsAndGaps:
          data.assumptionsAndGaps || 'No additional unverified gaps noted.',
        speculation: data.speculation || 'None.',
        citedIds: Array.isArray(data.citedIds) ? data.citedIds : [],
        timestamp: now,
      };

      onAddChatTurns(userTurn, assistantTurn);
      setQuestion('');
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to reach investigation model.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <main className="flex-1 p-4 lg:p-6 grid grid-cols-1 lg:grid-cols-12 gap-gutter-lg max-w-7xl w-full mx-auto items-start">
      <section aria-label="Investigation conversation" className="lg:col-span-8 flex flex-col gap-gutter-md">
        <div className="flex items-center justify-between">
          <h1 className="font-headline text-headline-md">Investigation Inquiry</h1>
          {dataMode === 'live' && <PendingAnalysisBadge label="Engine: PENDING_AI_ENGINE" />}
        </div>

        {turns.length === 0 ? (
          <EmptyStatePanel
            icon="forum"
            title="No Questions Submitted Yet"
            description={`Submit an evidence-grounded question about ${activeCase.id} below.`}
          />
        ) : (
          turns.map((turn) =>
          turn.role === 'user' ? (
            <div
              key={turn.id}
              className="p-4 rounded-sm bg-light-surface-container-high dark:bg-dark-surface-container-high border border-light-outline-variant dark:border-dark-outline-variant self-end max-w-2xl"
            >
              <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant block mb-1">
                {turn.author}
              </span>
              <p className="font-body text-body-md">{turn.question}</p>
            </div>
          ) : (
            <article
              key={turn.id}
              className="p-5 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant flex flex-col gap-gutter-md"
            >
              <div className="flex items-center justify-between border-b border-light-outline-variant dark:border-dark-outline-variant pb-2">
                <span className="font-mono text-mono-sm text-cyan-accent uppercase">
                  Evidence Synthesis
                </span>
                <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  {(turn.citedIds?.length || 0) > 0
                    ? `${turn.citedIds!.length} Source${turn.citedIds!.length > 1 ? 's' : ''} Retrieved`
                    : 'Case Index Queried'}
                </span>
              </div>

              <div className="p-3 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border-l-2 border-verified">
                <span className="font-label text-label-sm text-verified block mb-1">
                  Verified Facts
                </span>
                <p className="font-body text-body-sm">
                  {renderTextWithCitations(turn.verifiedFacts || '')}
                </p>
              </div>

              <div className="p-3 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border-l-2 border-warning">
                <span className="font-label text-label-sm text-warning block mb-1">
                  Assumptions &amp; Insufficient Evidence
                </span>
                <p className="font-body text-body-sm">
                  {renderTextWithCitations(turn.assumptionsAndGaps || '')}
                </p>
              </div>

              <div className="p-3 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border-l-2 border-light-outline dark:border-dark-outline">
                <span className="font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant block mb-1">
                  Speculation
                </span>
                <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
                  {renderTextWithCitations(turn.speculation || '')}
                </p>
              </div>
            </article>
          ))
        )}

        {errorMsg && <ErrorBanner message={errorMsg} onDismiss={() => setErrorMsg(null)} />}

        <form onSubmit={handleSubmit} className="flex gap-gutter-sm">
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder={`Ask an evidence-backed question about ${activeCase.id}...`}
            aria-label="Investigation question"
            className="flex-1 px-3 py-2 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant text-body-md focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-accent focus:border-cyan-accent"
          />
          <button
            type="submit"
            disabled={isLoading || !question.trim()}
            className="px-4 py-2 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-md disabled:opacity-60 whitespace-nowrap"
          >
            {isLoading ? 'Querying...' : 'Query Evidence'}
          </button>
        </form>
      </section>

      <aside
        aria-label="Retrieved evidence references"
        className="lg:col-span-4 p-5 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant flex flex-col gap-gutter-sm sticky top-24"
      >
        <h2 className="font-headline text-headline-md">Retrieved Sources</h2>
        {retrievedSources.map((doc) => (
          <button
            key={doc.id}
            type="button"
            onClick={() => onNavigate('evidence-explorer', { evidenceId: doc.id })}
            className="w-full text-left p-3 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant hover:border-cyan-accent"
          >
            <div className="flex justify-between font-mono text-mono-sm">
              <span className="text-light-primary dark:text-dark-primary">{doc.id}</span>
              <span className={doc.status === 'Verified' ? 'text-verified' : 'text-warning'}>
                {doc.status}
              </span>
            </div>
            <p className="font-body text-body-sm mt-1">
              {doc.fileName} · {doc.extractedClaims[0]?.citation || doc.location}
            </p>
          </button>
        ))}
      </aside>
    </main>
  );
};
