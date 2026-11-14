/**
 * Frontend feature flags. Turning a flag off hides the feature's UI entry
 * points and routes; the underlying code and API stay in the project.
 */
export const FEATURES = {
  /** AI travel assistant ("AI planner") — hidden for now. Set to true to restore. */
  assistant: false,
} as const;
