export interface WorkspaceSummary {
  id: string;
  label: string;
}

export interface MeProfile {
  userId: string;
  displayName: string;
  role: "inspector" | "field" | string;
  workspace: WorkspaceSummary;
}

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string) {
    super(code);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export function getApiBaseUrl(): string {
  return (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000")
    .trim()
    .replace(/\/+$/, "");
}

export async function fetchMe(
  accessToken: string,
  signal?: AbortSignal,
): Promise<MeProfile> {
  const baseUrl = getApiBaseUrl();
  let response: Response;
  try {
    response = await fetch(`${baseUrl}/v1/me`, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${accessToken}`,
      },
      cache: "no-store",
      signal,
    });
  } catch {
    throw new ApiError(0, "backend_unavailable");
  }

  if (!response.ok) {
    let code = `http_${response.status}`;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string" && body.detail) {
        code = body.detail;
      }
    } catch {
      // Ignore unparseable error payloads.
    }
    throw new ApiError(response.status, code);
  }

  return (await response.json()) as MeProfile;
}

export function formatRoleLabel(role: string): string {
  if (role === "inspector") {
    return "सफाई निरीक्षक";
  }
  if (role === "field") {
    return "फील्ड कर्मी";
  }
  return role;
}

export function mapLoginErrorToHindi(message: string): string {
  const lower = message.toLowerCase();
  if (lower.includes("missing_public_supabase_config")) {
    return "लॉगिन सेवा का सेटअप अधूरा है। व्यवस्थापक से संपर्क करें।";
  }
  if (
    lower.includes("invalid login credentials") ||
    lower.includes("invalid_credentials") ||
    lower.includes("email not confirmed")
  ) {
    return "ईमेल या पासवर्ड गलत है। कृपया दोबारा जाँचें।";
  }
  if (lower.includes("rate limit") || lower.includes("too many")) {
    return "बहुत अधिक प्रयास हुए हैं। कृपया एक मिनट बाद फिर प्रयास करें।";
  }
  return "लॉगिन सेवा से संपर्क नहीं हो पा रहा है। कृपया थोड़ी देर बाद प्रयास करें।";
}

export function mapApiErrorToHindi(error: unknown): {
  message: string;
  needsLogin: boolean;
  retryable: boolean;
} {
  if (error instanceof ApiError) {
    if (error.status === 401) {
      return {
        message: "आपका सत्र समाप्त हो गया है। कृपया फिर से लॉगिन करें।",
        needsLogin: true,
        retryable: false,
      };
    }
    if (error.status === 403) {
      return {
        message:
          "इस खाते के लिए कोई सक्रिय वार्ड कार्यक्षेत्र तय नहीं है। व्यवस्थापक से संपर्क करें।",
        needsLogin: false,
        retryable: false,
      };
    }
  }
  return {
    message: "बैकएंड सेवा अभी उपलब्ध नहीं है। इंटरनेट जाँचें या फिर प्रयास करें।",
    needsLogin: false,
    retryable: true,
  };
}
