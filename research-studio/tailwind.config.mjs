/** @type {import('tailwindcss').Config} */
export default {
  content: ["./src/**/*.{astro,html,md,mdx,js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#1F2533",
        muted: "#5E6472",
        accent: "#0B6B5F",
        accentSoft: "#D8EFE7",
        warm: "#B54A1A",
        signal: "#173A63",
        line: "#D8CFC0",
        bg: "#F6EFE4",
        paper: "#FFFAF2",
        sand: "#EFE0C7",
      },
      fontFamily: {
        sans: ["MiSans", "HarmonyOS Sans SC", "Alibaba PuHuiTi 3.0", "PingFang SC", "Microsoft YaHei UI", "sans-serif"],
        display: ["Alibaba PuHuiTi 3.0", "MiSans", "HarmonyOS Sans SC", "PingFang SC", "Microsoft YaHei UI", "sans-serif"],
        serif: ["Source Han Serif SC", "Songti SC", "STSong", "SimSun", "serif"],
        mono: ["JetBrains Mono", "ui-monospace", "monospace"],
      },
      maxWidth: {
        prose: "68ch",
        narrow: "48rem",
      },
      typography: {
        DEFAULT: {
          css: {
            color: "#1F2533",
            maxWidth: "none",
            "h2, h3, h4": { fontWeight: "600", color: "#173A63" },
            a: { color: "#0B6B5F", textDecoration: "underline", textUnderlineOffset: "3px" },
          },
        },
      },
    },
  },
};
