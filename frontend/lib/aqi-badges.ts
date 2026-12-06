
export type AQIDataSource = "openaq" | "synthetic" | "unavailable";

export interface DataSourceBadgeInfo {
  label: string;
  title: string;
  isRealStation: boolean;
}

const LIVE_LIKE_LABELS = new Set(["live", "current", "now", "real-time", "real time"]);

export function getDataSourceBadgeInfo(dataSource: AQIDataSource): DataSourceBadgeInfo {
  if (dataSource === "unavailable") {
    return {
      label: "Unavailable",
      title: "No current OpenAQ observation is available for this station",
      isRealStation: false,
    };
  }

  const isRealStation = dataSource === "openaq";
  return {
    label: isRealStation ? "Ground station" : "Estimated",
    title: isRealStation
      ? "Sourced from a real OpenAQ ground station — see the freshness badge for how recent this reading is"
      : "No live station nearby — statistically estimated, not a direct measurement",
    isRealStation,
  };
}

export function isFreshnessClaimingLabel(label: string): boolean {
  return LIVE_LIKE_LABELS.has(label.trim().toLowerCase());
}
