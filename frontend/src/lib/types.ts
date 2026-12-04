// Shared types mirroring the FastAPI response schemas

export interface UserSkill {
  id?: number;
  skill_id: number;
  name: string;
  category?: string;
  proficiency: 'beginner' | 'intermediate' | 'advanced';
  wants_to_learn?: boolean;
}

export interface ProofLink {
  id?: number;
  type: 'github' | 'portfolio' | 'project';
  url: string;
  title: string;
}

export interface User {
  id: number;
  name: string;
  email?: string;
  bio: string;
  college: string;
  year: string;
  availability_hours: number;
  availability_timeline: string;
  interests: string[];
  reputation: number;
  response_rate: number;
  completed_projects: number;
  skills: UserSkill[];
  proof_links: ProofLink[];
  is_verified?: boolean;
  is_admin?: boolean;
  status?: string;
  visibility?: Record<string, boolean>;
  notification_prefs?: Record<string, { in_app: boolean; email: boolean }>;
  open_to?: string[];
  startup_commitment?: string;
  hackathon_experience?: boolean;
  completeness?: { percent: number; missing: string[] };
  created_at?: string;
}

export interface Skill {
  id: number;
  name: string;
  category: string;
  is_approved?: boolean;
}

export interface ProjectSkill {
  skill_id: number;
  name: string;
  category?: string;
  priority: 'must' | 'nice';
  min_proficiency: string;
}

export interface ProjectRole {
  id?: number;
  title: string;
  commitment: string | null;
  slots: number;
  skills: ProjectSkill[];
}

export type PostType = 'project' | 'hackathon' | 'startup';

export interface Project {
  id: number;
  owner_id: number;
  owner_name: string;
  title: string;
  description: string;
  pitch: string;
  domain: string;
  post_type: PostType;
  stage: string;
  deadline: string | null;
  team_size: number;
  hours_per_week: number;
  mode: string;
  status: string;
  external_link: string;
  skills: ProjectSkill[];
  roles: ProjectRole[];
  safety_flags: string[];
  team_size_filled: number;
  interested_count: number;
  created_at?: string;
  // Hackathon fields
  event_name: string;
  event_url: string;
  start_date: string | null;
  end_date: string | null;
  registration_deadline: string | null;
  location: string;
  track_or_theme: string;
  max_team_size: number | null;
  // Startup fields
  industry: string;
  commitment: string | null;
  compensation: string;
  compensation_notes: string;
  looking_for_role: string;
}

export interface ScoreComponents {
  // Step 2 AI engine sub-scores (preferred)
  must_have?: number;
  semantic?: number;
  nice_to_have?: number;
  availability: number;
  interest: number;
  // Step 5 type-aware components
  timeline_fit?: number;
  team_fit?: number;
  experience_fit?: number;
  commitment_fit?: number;
  compensation_fit?: number;
  industry_fit?: number;
  // Legacy engine labels (kept for MATCHING_ENGINE=legacy responses)
  skill?: number;
  learning?: number;
  reputation?: number;
}

export interface RoleScore {
  id: number | null;
  title: string;
  score: number;
  slots: number;
  commitment: string;
}

export interface SkillMatch {
  name: string;
  priority: 'must' | 'nice';
  status: 'matched' | 'partial' | 'related' | 'missing';
  coverage: number;
  have: string | null;
  need: string;
  via: string | null;
}

export interface MatchBreakdown {
  weights?: Record<string, number>;
  matched?: SkillMatch[];
  partial?: SkillMatch[];
  related?: SkillMatch[];
  missing?: SkillMatch[];
  matched_skills?: string[];
  missing_skills?: string[];
  flags?: string[];
}

export interface SuggestedProject extends MatchBreakdown {
  project: Project;
  score: number;
  components: ScoreComponents;
  reasons: string[];
  matched_skill_ids?: number[];
  post_type?: PostType;
  best_role?: RoleScore | null;
  role_scores?: RoleScore[];
}

export interface InterestedCandidate extends MatchBreakdown {
  user: User;
  score: number;
  components: ScoreComponents;
  reasons: string[];
  is_super: boolean;
  has_interest: boolean;
  decision: string | null;
  matched_skill_ids?: number[];
}

export interface SuggestedCandidate extends MatchBreakdown {
  user: User;
  score: number;
  components: ScoreComponents;
  reasons: string[];
  matched_skill_ids?: number[];
}

export interface SkillSuggestion {
  id: number;
  entity_type: 'user' | 'project';
  entity_id: number;
  skill_id: number;
  name: string;
  category: string;
  confidence: number;
  source: string;
  model: string;
  status: 'suggested' | 'accepted' | 'rejected';
  created_at?: string;
}

export interface Match {
  id: number;
  project_id: number;
  project_title: string;
  candidate_id: number;
  candidate_name: string;
  owner_id: number;
  owner_name: string;
  status: string;
  chat_id: number | null;
  created_at: string;
  external_link?: string;
  candidate_email?: string | null;
  owner_email?: string | null;
}

export interface Message {
  id: number;
  chat_id: number;
  sender_id: number;
  sender_name: string;
  text: string;
  created_at: string;
}

export interface Chat {
  id: number;
  type: string;
  project_id: number | null;
  project_title: string;
  external_link: string;
  title: string;
  members: number[];
  muted: boolean;
  last_message: Message | null;
}

export interface AppNotification {
  id: number;
  type: string;
  title: string;
  body: string;
  link: string;
  read_at: string | null;
  created_at: string;
}

export interface Report {
  id: number;
  reporter_id: number;
  target_type: string;
  target_id: number;
  reason: string;
  status: string;
  resolution: string;
  created_at: string;
}

export interface AdminStats {
  users: number;
  verified_users: number;
  projects: number;
  open_projects: number;
  matches: number;
  messages: number;
  reports_open: number;
  skills: number;
}

export interface RatingAggregate {
  count: number;
  reliability: number;
  communication: number;
  skill: number;
  average: number;
}
