# Finding Nearby Cabs

Step 1 of the project in [ROADMAP.md](ROADMAP.md): given your latitude and longitude, find the nearest available cab and report its distance.

The distance is the great-circle distance (haversine formula) in `src/geo.hpp`. The fleet for this step is the five cabs in `src/fleet.hpp`.

## Build

From this folder, in PowerShell:

```powershell
.\build.ps1
```

That uses the Visual Studio 2022 Build Tools already installed on this machine and writes `bin\nearby_cabs.exe`.

## Run

```powershell
.\bin\nearby_cabs.exe --demo
.\bin\nearby_cabs.exe --check
.\bin\nearby_cabs.exe 51.508039 -0.128069
.\bin\nearby_cabs.exe
```

`--demo` places you at Trafalgar Square. With no arguments the program asks for a latitude and a longitude. `--check` only verifies the formula.

## What to try

- Run `--demo` and see who wins, and that CAB-104 is listed as off duty.
- Run it again with CAB-102's coordinates (`51.503324 -0.119543`). The distance to that cab should be about 0 km.
- Type a latitude outside -90 to 90 and confirm the prompt asks again.
