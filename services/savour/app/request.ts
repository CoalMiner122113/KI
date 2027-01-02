export const sessionExpired = "Open Savour again from KI → Services to start a new session.";

export async function request(path: string, options?: RequestInit) {
  const response = await fetch(path, {
    ...options,
    mode: "same-origin",
    // Safari sends Origin: null for POSTs under the page's no-referrer policy.
    // Keep the local Origin check intact and never send a referrer off-site.
    referrerPolicy: "same-origin",
    redirect: "error",
    cache: "no-store",
  });
  if (response.status === 401) throw new Error(sessionExpired);
  return response;
}
