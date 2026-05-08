import { defineConfig } from "astro/config";
import mdx from "@astrojs/mdx";
import tailwind from "@astrojs/tailwind";

// Once you have a real domain, uncomment the sitemap import + integration
// and update `site` below.
// import sitemap from "@astrojs/sitemap";

export default defineConfig({
  site: "https://caseforge.example.com",
  integrations: [mdx(), tailwind()],
  markdown: {
    shikiConfig: {
      theme: "github-light",
      wrap: true,
    },
  },
});
