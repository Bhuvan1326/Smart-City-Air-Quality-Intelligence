
SELECT COUNT(*) AS current_pune_live_stations
FROM monitoring_stations
WHERE station_code IN (
        'PUNE_LIVE_SPPU', 'PUNE_LIVE_DHANKAWADI', 'PUNE_LIVE_HADAPSAR',
        'PUNE_LIVE_NIGDI', 'PUNE_LIVE_PARK_STREET_WAKAD',
        'PUNE_LIVE_KATRAJ_DAIRY', 'PUNE_LIVE_GAVALINAGAR',
        'PUNE_LIVE_BHUMKAR_NAGAR'
      )
  AND is_active = true
  AND is_deleted = false;


SELECT station_code, name, city, state, country, station_type,
       openaq_location_id, latitude, longitude, ward_id, last_data_at
FROM monitoring_stations
WHERE station_code IN (
        'PUNE_LIVE_SPPU', 'PUNE_LIVE_DHANKAWADI', 'PUNE_LIVE_HADAPSAR',
        'PUNE_LIVE_NIGDI', 'PUNE_LIVE_PARK_STREET_WAKAD',
        'PUNE_LIVE_KATRAJ_DAIRY', 'PUNE_LIVE_GAVALINAGAR',
        'PUNE_LIVE_BHUMKAR_NAGAR'
      )
  AND is_active = true
  AND is_deleted = false
ORDER BY station_code;


SELECT station_code, name, openaq_location_id, is_active
FROM monitoring_stations
WHERE (station_code IN ('PUNE_LIVE_ALANDI', 'PUNE_LIVE_KARVE_ROAD')
       OR openaq_location_id IN (12042, 5661))
ORDER BY station_code;

SELECT COUNT(*) AS active_retired_stations
FROM monitoring_stations
WHERE (station_code IN ('PUNE_LIVE_ALANDI', 'PUNE_LIVE_KARVE_ROAD')
       OR openaq_location_id IN (12042, 5661))
  AND is_active = true;


SELECT station_code, name, openaq_location_id, latitude, longitude, is_active
FROM monitoring_stations
WHERE station_code IN (
        'PUNE_LIVE_PARK_STREET_WAKAD', 'PUNE_LIVE_KATRAJ_DAIRY',
        'PUNE_LIVE_GAVALINAGAR', 'PUNE_LIVE_BHUMKAR_NAGAR'
      )
ORDER BY station_code;


SELECT station_code, name
FROM monitoring_stations
WHERE station_code LIKE 'PUNE_LIVE_%'
  AND is_active = true
  AND is_deleted = false
  AND openaq_location_id IS NULL;


SELECT openaq_location_id, COUNT(*) AS station_rows
FROM monitoring_stations
WHERE openaq_location_id IS NOT NULL
GROUP BY openaq_location_id
HAVING COUNT(*) > 1;


SELECT station_code, name
FROM monitoring_stations
WHERE station_code LIKE 'PUNE_LIVE_%'
  AND is_active = true
  AND is_deleted = false
  AND (latitude IS NULL OR longitude IS NULL OR geometry IS NULL);


SELECT s.station_code, s.name, r.timestamp AS reading_timestamp,
       r.aqi, r.pm25, r.pm10, r.quality_flag
FROM monitoring_stations s
LEFT JOIN LATERAL (
    SELECT timestamp, aqi, pm25, pm10, quality_flag
    FROM aqi_readings
    WHERE station_id = s.id
      AND is_deleted = false
      AND quality_flag NOT IN ('invalid', 'synthetic')
    ORDER BY timestamp DESC
    LIMIT 1
) r ON true
WHERE s.station_code IN (
        'PUNE_LIVE_SPPU', 'PUNE_LIVE_DHANKAWADI', 'PUNE_LIVE_HADAPSAR',
        'PUNE_LIVE_NIGDI', 'PUNE_LIVE_PARK_STREET_WAKAD',
        'PUNE_LIVE_KATRAJ_DAIRY', 'PUNE_LIVE_GAVALINAGAR',
        'PUNE_LIVE_BHUMKAR_NAGAR'
      )
  AND s.is_active = true
  AND s.is_deleted = false
ORDER BY s.station_code;


SELECT s.station_code, s.is_active
FROM monitoring_stations s
WHERE s.station_code IN ('PUNE_LIVE_ALANDI', 'PUNE_LIVE_KARVE_ROAD')
  AND s.is_active = true
  AND s.is_deleted = false;

SELECT s.station_code, COUNT(r.id) AS preserved_readings
FROM monitoring_stations s
LEFT JOIN aqi_readings r ON r.station_id = s.id AND r.is_deleted = false
WHERE s.station_code IN ('PUNE_LIVE_ALANDI', 'PUNE_LIVE_KARVE_ROAD')
GROUP BY s.station_code;
