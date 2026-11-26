#pragma once

#include <algorithm>
#include <cmath>

// A point on Earth, using the same latitude/longitude a phone GPS reports.
// Latitude runs -90 (south pole) to +90 (north pole).
// Longitude runs -180 to +180, positive east of Greenwich.
struct Location {
    double latitude_deg = 0.0;
    double longitude_deg = 0.0;
};

// Mean radius of the Earth. Treating the planet as a sphere is enough for
// cab distances: across a city the error is a few metres, smaller than the
// jitter in a typical GPS reading.
constexpr double kEarthRadiusKm = 6371.0;

constexpr double kPi = 3.14159265358979323846;

inline double degrees_to_radians(double degrees) {
    return degrees * kPi / 180.0;
}

inline bool is_valid_location(Location point) {
    return point.latitude_deg >= -90.0 && point.latitude_deg <= 90.0 &&
           point.longitude_deg >= -180.0 && point.longitude_deg <= 180.0;
}

// Shortest distance over the Earth's surface, in kilometres.
//
// This is the haversine form of the great-circle distance:
//   1. Convert both latitudes, and the gap in longitude, from degrees to radians.
//   2. h = sin^2(dlat/2) + cos(lat1) * cos(lat2) * sin^2(dlon/2)
//      h is the square of half the straight-line chord between the points.
//   3. The angle at the centre of the Earth is 2 * atan2(sqrt(h), sqrt(1-h)).
//   4. Arc length = that angle (in radians) * the Earth's radius.
//
// atan2 stays accurate when the two points are only metres apart. A formula
// that uses acos loses digits in that same situation, which is exactly the
// range a cab search cares about.
inline double great_circle_distance_km(Location from, Location to) {
    const double lat1 = degrees_to_radians(from.latitude_deg);
    const double lat2 = degrees_to_radians(to.latitude_deg);
    const double dlat = lat2 - lat1;
    const double dlon = degrees_to_radians(to.longitude_deg - from.longitude_deg);

    const double sin_half_dlat = std::sin(dlat / 2.0);
    const double sin_half_dlon = std::sin(dlon / 2.0);
    const double h = sin_half_dlat * sin_half_dlat +
                     std::cos(lat1) * std::cos(lat2) * sin_half_dlon * sin_half_dlon;

    const double central_angle = 2.0 * std::atan2(std::sqrt(h), std::sqrt(std::max(0.0, 1.0 - h)));
    return kEarthRadiusKm * central_angle;
}
