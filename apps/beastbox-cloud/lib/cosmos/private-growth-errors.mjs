/** Credential-free diagnostics for the opt-in private growth worker. */
const safeLabel = value =>
  typeof value === "string" && /^[A-Za-z0-9_-]{1,64}$/.test(value) ? value : null;

export function safePrivateGrowthError(error) {
  const name = safeLabel(error?.name) || "Error";
  const code = safeLabel(error?.code);
  const candidate = Number.isInteger(error?.statusCode) ? error.statusCode : error?.status;
  const httpStatus = Number.isInteger(candidate) && candidate >= 100 && candidate <= 599
    ? candidate
    : null;
  return { error_name: name, error_code: code, http_status: httpStatus };
}
