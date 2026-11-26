#pragma once

#include "geo.hpp"

#include <algorithm>
#include <string>
#include <vector>

// One cab the matcher is allowed to see. In this step the fleet lives in
// memory. A later step will load the same fields from a file, then a database.
struct Cab {
    std::string id;
    std::string driver_name;
    Location location;
    bool available = true;
};

// A cab that can take the job, already paired with its distance from the user.
struct NearbyCab {
    std::string id;
    std::string driver_name;
    Location location;
    double distance_km = 0.0;
};

// Walk the fleet once, skip anyone who is off duty, then sort nearest first.
// A few dozen cabs do not need a spatial index. The scan is easy to check by
// hand, which matters more than speed until the fleet is large.
inline std::vector<NearbyCab> rank_available_cabs(const std::vector<Cab>& fleet, Location user) {
    std::vector<NearbyCab> ranked;
    ranked.reserve(fleet.size());

    for (const Cab& cab : fleet) {
        if (!cab.available) {
            continue;
        }
        NearbyCab row;
        row.id = cab.id;
        row.driver_name = cab.driver_name;
        row.location = cab.location;
        row.distance_km = great_circle_distance_km(user, cab.location);
        ranked.push_back(std::move(row));
    }

    std::stable_sort(ranked.begin(), ranked.end(), [](const NearbyCab& a, const NearbyCab& b) {
        return a.distance_km < b.distance_km;
    });
    return ranked;
}

// Five cabs around central London. CAB-104 is off duty, so a search must
// ignore it even when the user is standing next to it.
inline std::vector<Cab> sample_fleet() {
    return {
        {"CAB-101", "Amina Khan", {51.519413, -0.126957}, true},    // British Museum
        {"CAB-102", "Luis Ortega", {51.503324, -0.119543}, true},   // London Eye
        {"CAB-103", "Priya Shah", {51.508112, -0.075949}, true},     // Tower of London
        {"CAB-104", "Owen Blake", {51.508530, -0.128010}, false},   // just north of Trafalgar, off duty
        {"CAB-105", "Mei Chen", {51.530800, -0.123800}, true},       // King's Cross
    };
}

// Trafalgar Square. Used by --demo so the program can be run with no typing.
inline Location demo_user_location() {
    return Location{51.508039, -0.128069};
}
