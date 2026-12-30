type AlertBannerProps = {
  kind: "error" | "ok" | "info";
  message: string;
};

export default function AlertBanner({ kind, message }: AlertBannerProps) {
  if (!message) {
    return null;
  }
  const className =
    kind === "error"
      ? "alert-error"
      : kind === "ok"
        ? "alert-ok"
        : "alert-info";
  return (
    <p className={className} role={kind === "error" ? "alert" : "status"}>
      {message}
    </p>
  );
}
