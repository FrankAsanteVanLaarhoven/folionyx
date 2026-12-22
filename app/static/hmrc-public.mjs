// Public, unauthenticated resources only. Do not accept account identifiers.
export const guidance = "https://www.gov.uk/self-assessment-tax-returns";
export const changelog =
  "https://github.com/hmrc/income-tax-mtd-changelog#readme";
export const taxLogin =
  "https://www.gov.uk/log-in-register-hmrc-online-services";
const urls = [
  "https://www.gov.uk/api/content/self-assessment-tax-returns",
  "https://raw.githubusercontent.com/hmrc/income-tax-mtd-changelog/main/README.md",
];
export function releases(markdown) {
  const parts = markdown.split(/^### (\d{1,2} [A-Za-z]+ \d{4})\s*$/gm);
  const result = [];
  for (let i = 1; i < parts.length && result.length < 5; i += 2) {
    for (const section of parts[i + 1].split(/^#### /m).slice(1)) {
      const [title, ...body] = section.trim().split("\n");
      const note = body.find((line) => line.trim())?.trim() || "";
      if (!title.trim() || !note) continue;
      result.push({
        date: parts[i],
        title: title.slice(0, 140),
        note: note.slice(0, 220),
      });
      if (result.length === 5) break;
    }
  }
  if (!result.length) throw Error("Unrecognised HMRC changelog");
  return result;
}
export function guide(raw) {
  const obj = JSON.parse(raw);
  if (
    obj.base_path !== "/self-assessment-tax-returns" ||
    typeof obj.public_updated_at !== "string" ||
    !Number.isFinite(Date.parse(obj.public_updated_at)) ||
    typeof obj.title !== "string" ||
    !obj.title.trim()
  )
    throw Error("Unrecognised GOV.UK guide");
  return {
    title: obj.title.slice(0, 140),
    updated: new Date(obj.public_updated_at).toISOString().slice(0, 10),
  };
}
export async function refreshPublic({
  enabled = false,
  request = globalThis.fetch,
  signal,
} = {}) {
  if (enabled !== true || signal?.aborted)
    throw Error("External access disabled");
  return Promise.allSettled(
    urls.map(async (url, i) => {
      const controller = new AbortController();
      const stop = () => controller.abort();
      signal?.addEventListener("abort", stop, { once: true });
      const timer = setTimeout(stop, 10000);
      try {
        const r = await request(url, {
          credentials: "omit",
          cache: "no-store",
          referrerPolicy: "no-referrer",
          redirect: "error",
          signal: controller.signal,
        });
        if (!r.ok) throw Error("Source unavailable");
        const raw = await r.text();
        if (raw.length > 1500000 || controller.signal.aborted)
          throw Error("Update rejected");
        return i ? releases(raw) : guide(raw);
      } finally {
        clearTimeout(timer);
        signal?.removeEventListener("abort", stop);
      }
    }),
  );
}
