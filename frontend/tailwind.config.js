// Owner: Shared | Module: Frontend
/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    colors: {
      paper: "var(--paper)",
      ink: "var(--ink)",
      slate: "var(--slate)",
      line: "var(--line)",
      teal: "var(--teal)",
      alert: "var(--alert)",
      review: "var(--review)",
      panel: "var(--panel)",
      transparent: "transparent",
      current: "currentColor",
    },
    fontFamily: {
      serif: ['"Plus Jakarta Sans"', '"Inter"', "system-ui", "sans-serif"],
      sans: ['"Inter"', "system-ui", "-apple-system", "sans-serif"],
      mono: ['"JetBrains Mono"', "ui-monospace", "SFMono-Regular", "monospace"],
    },
    extend: {},
  },
  plugins: [],
};
