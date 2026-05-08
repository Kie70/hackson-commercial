import rss from "@astrojs/rss";
import { getCollection } from "astro:content";

export async function GET(context) {
  const reports = await getCollection("reports", ({ data }) => !data.draft);
  return rss({
    title: "CaseForge",
    description: "面向校园商赛的 AI 战队案例与工作流产出。",
    site: context.site,
    items: reports
      .sort((a, b) => b.data.date.valueOf() - a.data.date.valueOf())
      .map((r) => ({
        title: r.data.title,
        pubDate: r.data.date,
        description: r.data.summary,
        link: `/reports/${r.slug}/`,
      })),
  });
}
