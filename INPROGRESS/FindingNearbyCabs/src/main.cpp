#include "checks.hpp"
#include "fleet.hpp"

#include <cstdlib>
#include <iostream>
#include <limits>
#include <optional>
#include <string>
#include <vector>

namespace {

void print_usage() {
    std::cout
        << "Usage:\n"
        << "  nearby_cabs              prompt for your latitude and longitude\n"
        << "  nearby_cabs --demo       use Trafalgar Square and the sample fleet\n"
        << "  nearby_cabs <lat> <lon>  search from that point\n"
        << "  nearby_cabs --check      run the distance checks and stop\n";
}

std::optional<double> prompt_double(const char* label, double lo, double hi) {
    while (std::cin) {
        std::cout << label << std::flush;
        double value = 0.0;
        if (std::cin >> value) {
            if (value >= lo && value <= hi) {
                return value;
            }
            std::cout << "Enter a number from " << lo << " to " << hi << ".\n";
            continue;
        }
        if (std::cin.eof()) {
            return std::nullopt;
        }
        std::cin.clear();
        std::cin.ignore(std::numeric_limits<std::streamsize>::max(), '\n');
        std::cout << "Enter a number from " << lo << " to " << hi << ".\n";
    }
    return std::nullopt;
}

std::optional<Location> prompt_location() {
    std::cout << "Enter your location. Latitude first, then longitude.\n";
    const std::optional<double> latitude = prompt_double("  Latitude  (-90 to 90):  ", -90.0, 90.0);
    if (!latitude) {
        return std::nullopt;
    }
    const std::optional<double> longitude = prompt_double("  Longitude (-180 to 180): ", -180.0, 180.0);
    if (!longitude) {
        return std::nullopt;
    }
    return Location{*latitude, *longitude};
}

bool is_demo_flag(const std::string& arg) {
    return arg == "--demo" || arg == "-d";
}

bool is_check_flag(const std::string& arg) {
    return arg == "--check" || arg == "-c";
}

std::optional<Location> location_from_args(int argc, char** argv, bool& demo, bool& check_only) {
    demo = false;
    check_only = false;

    if (argc == 1) {
        return prompt_location();
    }
    if (argc == 2 && is_demo_flag(argv[1])) {
        demo = true;
        return demo_user_location();
    }
    if (argc == 2 && is_check_flag(argv[1])) {
        check_only = true;
        return std::nullopt;
    }
    if (argc == 3) {
        try {
            std::size_t lat_used = 0;
            std::size_t lon_used = 0;
            const std::string lat_text(argv[1]);
            const std::string lon_text(argv[2]);
            const double latitude = std::stod(lat_text, &lat_used);
            const double longitude = std::stod(lon_text, &lon_used);
            if (lat_used != lat_text.size() || lon_used != lon_text.size()) {
                return std::nullopt;
            }
            return Location{latitude, longitude};
        } catch (const std::exception&) {
            return std::nullopt;
        }
    }
    return std::nullopt;
}

void print_location(Location point) {
    std::cout.setf(std::ios::fixed);
    std::cout.precision(6);
    std::cout << point.latitude_deg << ", " << point.longitude_deg;
}

void print_search(Location user, bool demo, const std::vector<Cab>& fleet) {
    std::cout << "\nYou are at ";
    print_location(user);
    if (demo) {
        std::cout << "  (Trafalgar Square)";
    }
    std::cout << "\n\n";

    const std::vector<NearbyCab> ranked = rank_available_cabs(fleet, user);
    if (ranked.empty()) {
        std::cout << "No cabs are available right now.\n";
        return;
    }

    std::cout << "Available cabs, nearest first\n";
    std::cout.precision(3);
    int place = 1;
    for (const NearbyCab& cab : ranked) {
        std::cout << "  " << place++ << ". " << cab.id << "  " << cab.driver_name << "\n";
        std::cout << "       " << cab.distance_km << " km   at ";
        std::cout.precision(6);
        print_location(cab.location);
        std::cout << "\n";
        std::cout.precision(3);
    }

    bool any_off_duty = false;
    for (const Cab& cab : fleet) {
        if (!cab.available) {
            if (!any_off_duty) {
                std::cout << "\nOff duty, not considered:\n";
                any_off_duty = true;
            }
            std::cout << "  " << cab.id << "  " << cab.driver_name << "\n";
        }
    }

    const NearbyCab& nearest = ranked.front();
    std::cout << "\nNearest cab: " << nearest.id << " (" << nearest.driver_name << "), "
              << nearest.distance_km << " km away\n";
    std::cout << "Cab location: ";
    std::cout.precision(6);
    print_location(nearest.location);
    std::cout << "\n";
}

}  // namespace

int main(int argc, char** argv) {
    std::cout << "Finding Nearby Cabs\n\n";

    if (!run_distance_checks()) {
        return EXIT_FAILURE;
    }

    bool demo = false;
    bool check_only = false;
    const std::optional<Location> user = location_from_args(argc, argv, demo, check_only);
    if (check_only) {
        return EXIT_SUCCESS;
    }
    if (!user) {
        if (argc > 1) {
            print_usage();
        } else {
            std::cout << "No location entered.\n";
        }
        return EXIT_FAILURE;
    }
    if (!is_valid_location(*user)) {
        std::cout << "That location is outside the valid latitude/longitude range.\n";
        print_usage();
        return EXIT_FAILURE;
    }

    print_search(*user, demo, sample_fleet());
    return EXIT_SUCCESS;
}
