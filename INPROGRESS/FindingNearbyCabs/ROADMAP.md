# Finding Nearby Cabs

A C++ program that takes a user's latitude and longitude and reports the nearest available cab, using the great-circle distance.

The article lists GPS, a database, a payment gateway, map APIs, and cloud hosting. Those are parts of a finished product. This project earns them one at a time. Each phase is runnable on its own.

## Where each article technology lands

| Article term | What we actually build | Phase |
| --- | --- | --- |
| Geolocation | Latitude and longitude in, distance out | 1 |
| GPS tracking | The program receives position updates. A desktop has no GPS chip, so movement is simulated, then later fed by a file or a phone | 5 |
| DBMS | SQLite, a database that lives in one file and needs no server | 3 |
| Map APIs | A local page that plots the user and the cabs. Map tiles come from OpenStreetMap, which does not need an account | 6 |
| Payment gateway | A simulated charge and a receipt, once a ride has a fare. A real gateway needs a merchant account and secret keys | 7 |
| Cloud computing | Optional hosting, after the program already works on this machine | 8 |

## Phases

### 1. Distance and the nearest cab — in progress

Pure C++. A location type, the haversine form of the great-circle formula, a fleet held in memory, and a console program that prints the nearest available cab and how far it is.

Done when: the formula matches known distances, an off-duty cab is ignored, and `--demo` names a winner.

### 2. A fleet you can edit

Read cabs from a CSV file: id, driver, latitude, longitude, available. Change the file, run again, see a new ranking. No database yet, so the format stays visible in a text editor.

### 3. A local database

Move the fleet into SQLite. Add a user table and a ride-request table. The search reads from the database instead of the CSV.

### 4. A ride, not just a search

Asking for a cab creates a ride: nearest available cab, status (`requested`, `accepted`, `done`), and a fare from distance times a rate per kilometre. The chosen cab becomes busy so the next search skips it.

### 5. Positions that change

Advance each cab a short step toward the user and search again. This is the stand-in for a GPS update. The same function will later accept a new latitude and longitude from outside the program.

### 6. A map

Write the user, the cabs, and the chosen cab to a small JSON file, and open a local HTML page that draws them. Looking at the ranking on a map is how we check the formula against the real street layout.

### 7. A fare you can pay

Confirm the ride, record a fake card charge, and print a receipt. The payment code sits behind a small interface so a real gateway could replace the fake one later without rewriting the ride logic.

### 8. Somewhere else to run it

Package the program and the database so they can run on another machine. Only worth doing once phases 1–4 behave the way we want locally.

## Deliberately later

- An ellipsoid formula (Vincenty) for sub-metre accuracy over long distances. Inside one city the sphere is enough.
- A spatial index, once the fleet is thousands of cabs rather than five.
- Accounts, passwords, and a phone app. The matcher does not need them to be correct.
