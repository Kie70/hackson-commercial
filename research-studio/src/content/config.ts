import { defineCollection, z } from "astro:content";

const reports = defineCollection({
  type: "content",
  schema: z.object({
    title: z.string(),
    subtitle: z.string().optional(),
    summary: z.string(),                         // shown on index card
    date: z.coerce.date(),
    tags: z.array(z.string()).default([]),
    deck: z.string().optional(),                 // path to .pptx
    speech: z.string().optional(),               // path to .docx
    transcript: z.string().optional(),           // path to replay json
    figures: z.array(z.string()).default([]),    // paths to charts
    sources: z
      .array(z.object({ label: z.string(), url: z.string().url().optional() }))
      .default([]),
    methodology: z.string().optional(),          // one-liner
    release: z
      .object({
        runMode: z.string(),
        model: z.string(),
        runDate: z.string(),
        editorialHandling: z.string(),
        artifactLocation: z.string(),
      })
      .optional(),
    draft: z.boolean().default(false),
  }),
});

export const collections = { reports };
