/**
 * A.U.R.A. Memory Domain Model
 * Human-understandable retained knowledge without vector/Chroma jargon
 */

export type MemoryCategory =
  | 'about_you'
  | 'work_preferences'
  | 'conversation_preferences'
  | 'saved_knowledge';

export interface MemoryItem {
  id: string;
  category: MemoryCategory;
  title: string;
  content: string;
  createdAt: string;
  updatedAt: string;
  sourceTaskId?: string;
  isEditable: boolean;
  confidence?: number; // 0.0 - 1.0 confidence score
  retentionType?: 'deterministic_fact' | 'semantic_recall'; // semantic_recall marked [BACKEND-PENDING]
}

export interface MemorySummary {
  isEnabled: boolean;
  totalItems: number;
  categoryCounts: Record<MemoryCategory, number>;
  encryptedStorageBytes: number;
  lastUpdated: string;
}

export interface MemoryQuery {
  searchTerm?: string;
  category?: MemoryCategory | 'all';
}
