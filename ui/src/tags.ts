import type { TagAppearance } from './tag-appearance.js';
export type TagRole = 'setup' | 'earnings' | 'extended' | 'broken' | 'under50' | 'label';
export type Tag = { id: string; name: string; role: TagRole; appearance?: TagAppearance };
export type Preferences = { activeList: string; sort: string; tags: Tag[] };
