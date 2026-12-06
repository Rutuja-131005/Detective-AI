import React, { useState } from 'react';
import type { ConnectionNode, InvestigationCase, ScreenId } from '../types/investigation';
import { EmptyStatePanel } from './StatusFeedback';

interface EvidenceConnectionsViewProps {
  activeCase: InvestigationCase;
  onNavigate: (screen: ScreenId, options?: { evidenceId?: string }) => void;
}

export const EvidenceConnectionsView: React.FC<EvidenceConnectionsViewProps> = ({
  activeCase,
  onNavigate,
}) => {
  const [selectedId, setSelectedId] = useState<string>(activeCase.connections[0]?.id || '');

  const selectedNode =
    activeCase.connections.find((n) => n.id === selectedId) || activeCase.connections[0];

  const actorNodes = activeCase.connections.filter((n) => n.tier === 'actor');
  const eventNodes = activeCase.connections.filter((n) => n.tier === 'event');
  const docNodes = activeCase.connections.filter((n) => n.tier === 'document');

  const isConnectedToSelected = (node: ConnectionNode): boolean => {
    if (!selectedNode) return false;
    if (node.id === selectedNode.id) return true;
    return (
      selectedNode.linkedToIds.includes(node.id) ||
      node.linkedToIds.includes(selectedNode.id) ||
      node.supportingSources.some((src) => selectedNode.supportingSources.includes(src))
    );
  };

  const nodeBorderClass = (node: ConnectionNode, isSelected: boolean): string => {
    if (isSelected) return 'border-cyan-accent ring-1 ring-cyan-accent/40';
    if (node.accent === 'contradiction') return 'border-contradiction/60';
    if (node.accent === 'verified') return 'border-verified/50';
    return 'border-light-outline-variant dark:border-dark-outline-variant';
  };

  const labelColorClass = (node: ConnectionNode): string => {
    if (node.accent === 'cyan') return 'text-cyan-accent';
    if (node.accent === 'verified') return 'text-verified';
    if (node.accent === 'contradiction') return 'text-contradiction';
    return 'text-light-primary dark:text-dark-primary';
  };

  return (
    <main className="flex-1 p-4 lg:p-6 grid grid-cols-1 lg:grid-cols-12 gap-gutter-lg max-w-7xl w-full mx-auto items-start">
      <section
        aria-label="Relationship visualization"
        className="lg:col-span-8 p-5 rounded-sm bg-light-surface-container-lowest dark:bg-dark-surface-container-lowest border border-light-outline-variant dark:border-dark-outline-variant flex flex-col gap-gutter-md"
      >
        <div className="flex items-center justify-between">
          <h1 className="font-headline text-headline-md truncate">
            {activeCase.id} Entity &amp; Evidence Network
          </h1>
          <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant hidden sm:inline">
            Click node to inspect
          </span>
        </div>

        <div className="rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant p-5 flex flex-col gap-gutter-lg">
          {activeCase.connections.length === 0 ? (
            <EmptyStatePanel
              icon="hub"
              title="No Entity Connections Extracted Yet"
              description="Upload evidence and run the investigation orchestrator to construct actor, event, and document connections."
              actionLabel="Upload Evidence"
              onAction={() => onNavigate('evidence-upload')}
            />
          ) : (
            <>
              {/* Tier 1: Actors / Suspects */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-gutter-sm">
            {actorNodes.map((node) => {
              const isSelected = selectedNode?.id === node.id;
              const related = isConnectedToSelected(node);
              return (
                <button
                  key={node.id}
                  type="button"
                  onClick={() => setSelectedId(node.id)}
                  className={`p-3 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border text-left min-w-0 transition-opacity ${nodeBorderClass(
                    node,
                    isSelected
                  )} ${related ? 'opacity-100' : 'opacity-60 hover:opacity-100'}`}
                >
                  <span className={`font-mono text-mono-sm block ${labelColorClass(node)}`}>
                    {node.categoryLabel}
                  </span>
                  <span className="font-title text-title-md truncate block">{node.title}</span>
                </button>
              );
            })}
          </div>

          {/* Tier 2: Locations & Events */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-gutter-sm">
            {eventNodes.map((node) => {
              const isSelected = selectedNode?.id === node.id;
              const related = isConnectedToSelected(node);
              return (
                <button
                  key={node.id}
                  type="button"
                  onClick={() => setSelectedId(node.id)}
                  className={`p-3 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border text-left min-w-0 transition-opacity ${nodeBorderClass(
                    node,
                    isSelected
                  )} ${related ? 'opacity-100' : 'opacity-60 hover:opacity-100'}`}
                >
                  <span className={`font-mono text-mono-sm block ${labelColorClass(node)}`}>
                    {node.categoryLabel}
                  </span>
                  <span className="font-title text-title-md truncate block">{node.title}</span>
                </button>
              );
            })}
          </div>

          {/* Tier 3: Source Documents */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-gutter-sm">
            {docNodes.map((node) => {
              const isSelected = selectedNode?.id === node.id;
              const related = isConnectedToSelected(node);
              return (
                <button
                  key={node.id}
                  type="button"
                  onClick={() => setSelectedId(node.id)}
                  className={`p-3 rounded-sm bg-light-surface-container-high dark:bg-dark-surface-container-high border text-left min-w-0 transition-opacity ${nodeBorderClass(
                    node,
                    isSelected
                  )} ${related ? 'opacity-100' : 'opacity-60 hover:opacity-100'}`}
                >
                  <span className={`font-mono text-mono-sm block ${labelColorClass(node)}`}>
                    {node.categoryLabel}
                  </span>
                  <span className="font-body text-body-sm truncate block">{node.title}</span>
                </button>
              );
            })}
          </div>
            </>
          )}
        </div>
      </section>

      {selectedNode && (
        <aside
          aria-label="Selected relationship inspector"
          className="lg:col-span-4 p-5 rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant flex flex-col gap-gutter-md sticky top-24"
        >
          <span className="font-mono text-mono-sm text-cyan-accent uppercase">
            Relationship Inspector
          </span>
          <h2 className="font-title text-title-md">{selectedNode.relTitle}</h2>
          <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
            {selectedNode.relDescription}
          </p>
          <div className="p-3 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant">
            <span className="font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant block">
              Supporting Sources
            </span>
            <div className="flex flex-wrap gap-2 mt-1">
              {selectedNode.supportingSources.map((src) => (
                <button
                  key={src}
                  type="button"
                  onClick={() => onNavigate('evidence-explorer', { evidenceId: src })}
                  className="font-mono text-mono-sm text-light-primary dark:text-dark-primary hover:underline"
                >
                  {src}
                </button>
              ))}
            </div>
          </div>
          <button
            type="button"
            onClick={() =>
              onNavigate('evidence-explorer', {
                evidenceId: selectedNode.supportingSources[0],
              })
            }
            className="inline-flex items-center justify-center px-4 py-2 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-md"
          >
            Inspect Source Documents
          </button>
        </aside>
      )}
    </main>
  );
};
