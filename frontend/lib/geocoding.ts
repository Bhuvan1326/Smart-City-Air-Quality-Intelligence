
export interface GeocodeResult {
  latitude: number;
  longitude: number;
  placeName: string;
}

export class GeocodingError extends Error {}

export async function geocodeLocation(
  query: string,
  options?: { city?: string; proximity?: [number, number] }
): Promise<GeocodeResult> {
  const trimmed = query.trim();
  if (!trimmed) {
    throw new GeocodingError("Please enter a location.");
  }

  const token = process.env.NEXT_PUBLIC_MAPBOX_TOKEN;
  if (!token) {
    throw new GeocodingError(
      "Location lookup is not configured (missing Mapbox token)."
    );
  }

  const fullQuery = options?.city ? `${trimmed}, ${options.city}` : trimmed;
  const params = new URLSearchParams({
    access_token: token,
    limit: "1",
    country: "in",
  });
  if (options?.proximity) {
    params.set("proximity", `${options.proximity[0]},${options.proximity[1]}`);
  }

  let response: Response;
  try {
    response = await fetch(
      `https://api.mapbox.com/geocoding/v5/mapbox.places/${encodeURIComponent(
        fullQuery
      )}.json?${params.toString()}`
    );
  } catch {
    throw new GeocodingError(
      "Location could not be found. Please enter a more specific location."
    );
  }

  if (!response.ok) {
    throw new GeocodingError(
      "Location could not be found. Please enter a more specific location."
    );
  }

  const data = await response.json();
  const feature = data?.features?.[0];
  if (!feature || !Array.isArray(feature.center)) {
    throw new GeocodingError(
      "Location could not be found. Please enter a more specific location."
    );
  }

  const [longitude, latitude] = feature.center;
  return {
    latitude,
    longitude,
    placeName: feature.place_name ?? trimmed,
  };
}
