#pragma once

#include "geo.hpp"

#include <cmath>
#include <iostream>

// Fixed pairs with published distances, so a change to the formula is caught
// before the program offers anyone a cab.

struct DistanceCheck {
    const char* name;
    Location from;
    Location to;
    double expected_km;
    double tolerance_km;
};

inline bool expect_distance(const DistanceCheck& check) {
    const double got = great_circle_distance_km(check.from, check.to);
    const double error = std::fabs(got - check.expected_km);
    const bool ok = error <= check.tolerance_km;

    std::cout << (ok ? "  ok   " : "  FAIL ") << check.name << ": " << got << " km";
    if (!ok) {
        std::cout << " (expected " << check.expected_km << " +/- " << check.tolerance_km << ")";
    }
    std::cout << "\n";
    return ok;
}

inline bool run_distance_checks() {
    std::cout << "Checking the great-circle formula\n";

    // One degree of longitude on the equator is radius * pi / 180.
    const double one_degree_km = kEarthRadiusKm * kPi / 180.0;

    // Movable Type's worked example, rounded to 0.1 km:
    // 50°03'59"N, 5°42'53"W  to  58°38'38"N, 3°04'12"W.
    const bool ok =
        expect_distance({"1 degree of longitude at the equator",
                         {0.0, 0.0},
                         {0.0, 1.0},
                         one_degree_km,
                         0.001}) &&
        expect_distance({"same point twice", {51.5, -0.12}, {51.5, -0.12}, 0.0, 0.000001}) &&
        expect_distance({"worked example, about 968.9 km",
                         {50.0 + 3.0 / 60.0 + 59.0 / 3600.0, -(5.0 + 42.0 / 60.0 + 53.0 / 3600.0)},
                         {58.0 + 38.0 / 60.0 + 38.0 / 3600.0, -(3.0 + 4.0 / 60.0 + 12.0 / 3600.0)},
                         968.9,
                         0.1});

    if (!ok) {
        std::cout << "Distance checks failed. The cab search will not run.\n";
    }
    return ok;
}
