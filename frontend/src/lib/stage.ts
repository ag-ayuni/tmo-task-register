/**
 * The project stage shown beside the page titles (1.34). An administrator chooses it on System settings ›
 * Project stage; everyone sees the change at their next page load. Before 1.34 it was fixed at build time
 * (VITE_APP_STAGE), which is no longer read.
 */
export type AppStage = 'development' | 'testing' | 'uat' | 'go_live' | 'hypercare';

export const STAGES: { id: AppStage; label: string; tip: string; text: string }[] = [
  { id: 'development', label: 'Under development', text: 'Features are still being built; the data may be sample data.',
    tip: 'This application is still under development: features may change, and the data shown may be sample data.' },
  { id: 'testing', label: 'Under testing', text: 'The team is testing the application; report anything that does not work.',
    tip: 'This application is being tested: report anything that does not work as expected.' },
  { id: 'uat', label: 'UAT', text: 'User acceptance testing: the work groups try it with real work before go-live.',
    tip: 'User acceptance testing: the work groups use it with real work and confirm it is ready for go-live.' },
  { id: 'go_live', label: 'Go live', text: 'In use for real work: the register is the official one.',
    tip: 'The application is live: the register is the official one.' },
  { id: 'hypercare', label: 'Hypercare', text: 'The first weeks after go-live, with close support: report any issue at once.',
    tip: 'Hypercare: the first weeks after go-live, with close support. Report any issue at once.' },
];

export const stageOf = (id?: string | null) => STAGES.find((s) => s.id === id) ?? STAGES[0];
