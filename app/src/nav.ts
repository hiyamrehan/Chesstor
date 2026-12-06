import type { Screen } from "./ui";

/**
 * Where the phone's back button goes from each screen. It matches the in-app back buttons.
 * `null` means "leave the app" (root screens). The splash ignores the back button.
 */
const PARENT: Record<Screen, Screen | null | "ignore"> = {
  splash: "ignore",
  login: null,
  signup: "login",
  home: null,
  color: "home",
  setup: "color",
  live: "home",
  pgn: "home",
  video: "home",
  loading: "home",
  result: "home",
  analytics: "home",
  profile: "home",
};

export function backTarget(screen: Screen): Screen | null | "ignore" {
  return PARENT[screen];
}
