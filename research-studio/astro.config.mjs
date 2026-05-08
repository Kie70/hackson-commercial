import { defineConfig } from "astro/config";
import mdx from "@astrojs/mdx";
import tailwind from "@astrojs/tailwind";

// Once you have a real domain, uncomment the sitemap import + integration
// and update `site` below.
// import sitemap from "@astrojs/sitemap";

const site =
  process.env.SITE_URL
  ?? (process.env.VERCEL_URL ? `https://${process.env.VERCEL_URL}` : "http://localhost:4321");

export default defineConfig({
  site,
  integrations: [mdx(), tailwind()],
  markdown: {
    shikiConfig: {
      theme: "github-light",
      wrap: true,
    },
  },
});
