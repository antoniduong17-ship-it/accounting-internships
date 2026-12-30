#!/usr/bin/env python3
"""Makes trains.json: the MBTA's subway and commuter rail lines, stations, tracks and one weekday morning's timetable.

Run it again when the timetable changes (a few times a year; the MBTA calls the editions Winter, Spring, Summer, Fall):

    python3 -I tools/trains.py 2027-04-14                         a date in the new timetable: an ordinary weekday, no holiday
    python3 -I tools/trains.py 2027-04-14 path/MBTA_GTFS.zip      the same with a feed you already have

Without a zip it downloads https://cdn.mbta.com/MBTA_GTFS.zip (25 MB) into tools/dl/. It reads site/towns.json, the site's
list of Massachusetts towns, and writes site/trains.json. It stops with a message when the lists below no longer fit the
feed (a station was renamed, a town got a second one). Python 3.9 or later, standard library only.

The winter edition, from which trains.json was made first, ends on April 3, 2027.

What is in trains.json besides the agreed keys:
  lines[].branches[].every  minutes between trains at the stations only this branch serves; the line's own "every" is the
                            average over all its stations, so it is smaller where branches share a track
  lines[].branches[].at     for every stop, its point's number in the branch's path
  lines[].branches[].runs   the trains: [[way, pattern, start, start, ...], ...]. way 1 runs in the order of stops, -1 the
                            other way. start is the minute after midnight the train leaves its first stop. pattern has one
                            sign for the first stop's place in the train's direction, then one per following stop: the
                            minutes since the last stop (0-9, a-z, A-Z for 0 to 61), or "-" where the train doesn't stop.
  lines[].group             lines with the same word share their platforms ("CR" is commuter rail)
  changes                   [[station, from, to, minutes], ...] for changing trains inside a station, by group; with + or -
                            behind it where only the trains of way 1 or -1 are meant
  start                     {town: [stations]} where trips start: the station in the town's center, or all main
                            downtown stations for Boston. Towns with a single station are left out.
"""
import collections, csv, datetime, io, json, math, os, re, statistics, sys, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
FEED = "https://cdn.mbta.com/MBTA_GTFS.zip"
TOWNS = [os.path.join(HERE, "..", "site", "towns.json")]
FIRST, LAST = 4 * 60, 10 * 60                 # trains that start in between are kept, in minutes after midnight
WIGGLE = 4                                  # metres a drawn track may be off; 12 metres are one pixel at 8 times zoom

# Where a trip to or from "Boston" may start and end: the stations in and around the business districts.
DOWNTOWN = ["South Station", "Downtown Crossing", "Park Street", "State", "Government Center", "Haymarket", "North Station",
            "Aquarium", "Bowdoin", "Back Bay", "Copley", "Arlington", "Boylston", "Chinatown", "Tufts Medical Center"]
# The station that suits the town's center best (town hall, main street), for towns with several.
CENTER = {
    "Andover": "Andover", "Attleboro": "Attleboro", "Belmont": "Belmont", "Beverly": "Beverly", "Brockton": "Brockton",
    "Brookline": "Brookline Village", "Cambridge": "Central", "Canton": "Canton Center", "Concord": "Concord",
    "Dedham": "Endicott", "Fitchburg": "Fitchburg", "Franklin": "Franklin", "Gloucester": "Gloucester",
    "Haverhill": "Haverhill", "Hingham": "West Hingham", "Malden": "Malden Center", "Medford": "Medford/Tufts",
    "Melrose": "Melrose/Cedar Park", "Milton": "Milton", "Natick": "Natick Center", "Needham": "Needham Center",
    "New Bedford": "New Bedford", "Newton": "Newton Centre", "Norwood": "Norwood Central", "Quincy": "Quincy Center",
    "Revere": "Revere Beach", "Scituate": "Greenbush", "Somerville": "Gilman Square", "Wakefield": "Wakefield",
    "Waltham": "Waltham", "Wellesley": "Wellesley Square", "Weston": "Kendal Green", "Westwood": "Islington",
    "Weymouth": "East Weymouth", "Wilmington": "Wilmington", "Winchester": "Winchester Center"}
# Stations on a town line, named for both towns. The feed gives them to the other town.
SHARED = {"Holbrook": "Holbrook/Randolph", "Wenham": "Hamilton/Wenham"}
CLOSED = {"River Works"}                    # for employees of the plant there only
# Changes on foot between stations. The first is the MBTA's own figure; the others are street walks of 330 to 450 metres
# at 80 metres a minute, a third longer than the straight line, plus two minutes for stairs.
WALKS = [("Downtown Crossing", "Park Street", 6), ("Back Bay", "Copley", 8), ("Kenmore", "Lansdowne", 8),
         ("Downtown Crossing", "State", 7)]
# Minutes for a change where the feed gives none: on the same platform, between platforms, between trains at the two
# big terminals, where the feed knows no tracks.
SAME, OTHER, RAIL, TERMINAL = 1, 3, 3, 5

SIGNS = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"


def family(route):
    """Lines that share their platforms: "CR" for commuter rail, "Green", "Red", ... Worcester trains have platforms of
    their own at Back Bay, farther from the Orange Line."""
    return route if route == "CR-Worcester" else route.split("-")[0]


# ---------------------------------------------------------------- the feed

class Day:
    """One day's trains, read from the feed."""

    def __init__(self, path, day):
        z = zipfile.ZipFile(path)
        rows = lambda name: csv.DictReader(io.TextIOWrapper(z.open(name), "utf-8-sig", newline=""))
        self.version = next(rows("feed_info.txt"))["feed_version"]
        self.routes = {r["route_id"]: r for r in rows("routes.txt") if r["route_type"] in ("0", "1", "2")}
        key, week = day.strftime("%Y%m%d"), day.strftime("%A").lower()
        on = {c["service_id"] for c in rows("calendar.txt") if c[week] == "1" and c["start_date"] <= key <= c["end_date"]}
        self.holiday = ""
        for c in rows("calendar_dates.txt"):
            if c["date"] == key:
                self.holiday = self.holiday or c["holiday_name"]
                (on.add if c["exception_type"] == "1" else on.discard)(c["service_id"])
        self.trips = {t["trip_id"]: t for t in rows("trips.txt") if t["route_id"] in self.routes and t["service_id"] in on}
        used = {t["service_id"] for t in self.trips.values()}
        self.unusual = sorted(c["service_id"] for c in rows("calendar_attributes.txt")
                              if c["service_id"] in used and c["service_schedule_typicality"] != "1")
        self.stops = {s["stop_id"]: s for s in rows("stops.txt")}
        self.times = collections.defaultdict(list)      # trip: [(platform, arrival, departure, may board, may leave)]
        for r in rows("stop_times.txt"):
            if r["trip_id"] in self.trips:
                self.times[r["trip_id"]].append((int(r["stop_sequence"]), r["stop_id"], minute(r["arrival_time"]),
                                                 minute(r["departure_time"]), r["pickup_type"] != "1", r["drop_off_type"] != "1"))
        for t, v in self.times.items():
            self.times[t] = [x[1:] for x in sorted(v)]
        self.platforms = collections.defaultdict(set)   # platform: families of lines that stop there
        for t, v in self.times.items():
            for x in v:
                self.platforms[x[0]].add(family(self.trips[t]["route_id"]))
        shapes = {t["shape_id"] for t in self.trips.values()}
        points = collections.defaultdict(list)
        for r in rows("shapes.txt"):
            if r["shape_id"] in shapes:
                points[r["shape_id"]].append((int(r["shape_pt_sequence"]), float(r["shape_pt_lat"]), float(r["shape_pt_lon"])))
        self.shapes = {k: [p[1:] for p in sorted(v)] for k, v in points.items()}
        self.transfers = self.read_transfers(rows("transfers.txt"))

    def station(self, platform):
        return self.stops[platform]["parent_station"] or platform

    def name(self, stop):
        return self.stops[self.station(stop)]["stop_name"]

    def read_transfers(self, rows):
        """{(platform, platform): minutes} for changing trains: the MBTA's figures, which include a small buffer."""
        found, never = {}, set()
        for r in rows:
            a, b = r["from_stop_id"], r["to_stop_id"]
            if a in self.platforms and b in self.platforms and not r["from_trip_id"]:
                if r["transfer_type"] == "3":
                    never.add((a, b))
                elif r["transfer_type"] == "2":
                    found[a, b] = math.ceil(int(r["min_transfer_time"]) / 60)
        inside = collections.defaultdict(list)
        for p in self.platforms:
            inside[self.station(p)].append(p)
        for group in inside.values():
            for a in group:
                for b in group:
                    if (a, b) not in found and (a, b) not in never:
                        if min(self.platforms[a]).startswith("CR") and min(self.platforms[b]).startswith("CR"):
                            found[a, b] = TERMINAL if self.name(a) in ("South Station", "North Station") else RAIL
                        else:
                            found[a, b] = SAME if a == b else OTHER
        at = collections.defaultdict(list)
        for p in self.platforms:
            at[self.name(p)].append(p)
        for x, y, m in WALKS:
            for a in at[x]:
                for b in at[y]:
                    for pair in ((a, b), (b, a)):
                        found.setdefault(pair, m)
        return found


def minute(clock):
    h, m, s = clock.split(":")
    return int(h) * 60 + int(m)


def fetch(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    request = urllib.request.Request(FEED, headers={"User-Agent": "timetable build script (python urllib)"})
    with urllib.request.urlopen(request, timeout=300) as r, open(path, "wb") as f:
        for part in iter(lambda: r.read(1 << 20), b""):
            f.write(part)


# ---------------------------------------------------------------- geometry, in metres on a flat map around Boston

DEG = math.pi / 180 * 6371000
flat = lambda p: (p[1] * DEG * math.cos(math.radians(42.35)), p[0] * DEG)
round5 = lambda p: (round(p[0], 5), round(p[1], 5))


def nearest(q, path, start=0):
    """(metres away, segment number, share of the segment, point) of the point on a path nearest to q."""
    x, y = flat(q)
    best = (1e12,)
    for i in range(start, len(path) - 1):
        (ax, ay), (bx, by) = flat(path[i]), flat(path[i + 1])
        dx, dy = bx - ax, by - ay
        long2 = dx * dx + dy * dy
        t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / long2)) if long2 else 0
        d = math.hypot(x - ax - t * dx, y - ay - t * dy)
        if d < best[0]:
            a, b = path[i], path[i + 1]
            best = (d, i, t, (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
    return best


def simplify(path, wiggle):
    """Douglas and Peucker: drop points as long as the line stays within so many metres."""
    keep = {0, len(path) - 1}
    todo = [(0, len(path) - 1)]
    pts = [flat(p) for p in path]
    while todo:
        a, b = todo.pop()
        (ax, ay), (bx, by) = pts[a], pts[b]
        dx, dy = bx - ax, by - ay
        long2 = dx * dx + dy * dy
        far, at = 0, None
        for i in range(a + 1, b):
            x, y = pts[i]
            t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / long2)) if long2 else 0
            d = math.hypot(x - ax - t * dx, y - ay - t * dy)
            if d > far:
                far, at = d, i
        if far > wiggle:
            keep.add(at)
            todo += [(a, at), (at, b)]
    return [path[i] for i in sorted(keep)]


def encode(path):
    """Google's encoded polyline, 5 decimals."""
    out, last = [], [0, 0]
    for p in path:
        for k in (0, 1):
            v = round(p[k] * 1e5)
            d, last[k] = v - last[k], v
            d = ~(d << 1) if d < 0 else d << 1
            while d >= 32:
                out.append(chr((32 | (d & 31)) + 63))
                d >>= 5
            out.append(chr(d + 63))
    return "".join(out)


# ---------------------------------------------------------------- lines, branches, stations

def outward(day, t):
    """The trip's stops and track in the feed's direction 0, whichever way it runs."""
    way = 1 if day.trips[t]["direction_id"] == "0" else -1
    return way, day.times[t][::way], day.shapes[day.trips[t]["shape_id"]][::way]


def find_branches(day, route, trips):
    """The line's branches: [{"raw": track, "stops": [station ids in order]}], the one with the most stops first.

    A branch is a track that trains use from end to end. Trains that cover part of it belong to it too. A subway track
    needs three trains between 6 and 9:30: a tram on its way from the depot doesn't make a branch."""
    served, count = collections.defaultdict(set), collections.Counter()
    for t in trips:
        way, stops, _ = outward(day, t)
        shape = day.trips[t]["shape_id"], way
        count[shape] += route.startswith("CR") or 360 <= day.times[t][0][2] <= 570
        served[shape] |= {day.station(x[0]) for x in stops if day.name(x[0]) not in CLOSED}
    branches = []
    for shape in sorted(served, key=lambda s: (-len(served[s]), -count[s], s)):
        path = day.shapes[shape[0]][::shape[1]]
        for b in branches:                              # the same track in the other direction, or a part of it
            if along(path, b["raw"]):
                b["stops"] |= served[shape]
                break
        else:
            if count[shape] >= (1 if route.startswith("CR") else 3):
                branches.append({"raw": path, "stops": set(served[shape]), "trips": []})
    for b in branches:
        b["stops"] = sorted(b["stops"], key=lambda s: nearest(position(day, s), b["raw"])[1:3])
    return branches


def along(path, other):
    """Whether a track follows another one all the way. The two directions may part for a moment, as at stations."""
    some = path[::3]
    return sum(nearest(p, other)[0] > 60 for p in some) < len(some) / 25


def position(day, stop):
    return float(day.stops[stop]["stop_lat"]), float(day.stops[stop]["stop_lon"])


def fits(stops, branch):
    """The places of a trip's stops on a branch, or None when it runs elsewhere."""
    place = {s: i for i, s in enumerate(branch["stops"])}
    found = [place.get(s) for s in stops]
    return found if None not in found and found == sorted(set(found)) else None


def lay_tracks(day, lines, wiggle=WIGGLE):
    """Fills in each branch's path and "at". Lines that share a track get exactly the same points there."""
    spot, parts = {}, {}                                # station's point on the track; track between two stations
    for fam in ["CR", "Red", "Mattapan", "Orange", "Green", "Blue"]:
        mine = [b for l in lines if l["id"].split("-")[0] == fam for b in l["branches"]]
        everywhere = {s for b in mine for s in b["stops"]}
        for b in mine:
            raw = b["raw"]
            passed = []                                 # all this family's stations along the track, stops or not
            for s in everywhere:
                d, i, t, p = nearest(position(day, s), raw)
                if s in b["stops"] or d < 45:
                    passed.append((i, t, s, p))
            passed.sort()
            path, at = [], {}
            for (i, t, s, p), (j, u, s2, p2) in zip(passed, passed[1:]):
                a, z = spot.setdefault((fam, s), round5(p)), spot.setdefault((fam, s2), round5(p2))
                piece = [a] + [round5(q) for q in raw[i + 1:j + 1]] + [z]
                known = parts.get((fam, s, s2))
                if known and all(nearest(q, known)[0] < 45 for q in piece):
                    piece = known
                else:
                    piece = simplify(piece, wiggle)
                    parts.setdefault((fam, s, s2), piece)
                at[s] = len(path) - 1 if path else 0
                path += piece[1:] if path else piece
                at[s2] = len(path) - 1
            b["path"], b["at"] = path, [at[s] for s in b["stops"]]
    return spot


def runs(day, branches, trips):
    """Sorts the trips onto the branches and packs them. Returns the trips that fit nowhere."""
    packed = [collections.defaultdict(list) for _ in branches]
    lost, same = [], {}
    for t in sorted(trips, key=lambda t: day.times[t][0][2]):
        way, stops, _ = outward(day, t)
        stops = [x for x in stops if day.name(x[0]) not in CLOSED]
        shape = day.trips[t]["shape_id"]
        for k, (b, into) in enumerate(zip(branches, packed)):
            if (shape, k) not in same:
                same[shape, k] = along(day.shapes[shape], b["raw"])
            places = fits([day.station(x[0]) for x in stops], b)
            if places and same[shape, k]:
                break
        else:
            lost.append(t)
            continue
        n = len(b["stops"])
        if way < 0:
            places, stops = [n - 1 - i for i in places[::-1]], stops[::-1]
        clock = [x[2] for x in stops[:-1]] + [stops[-1][1]]
        sign, last = SIGNS[places[0]], places[0]
        for (p, m), (q, m2) in zip(zip(places, clock), zip(places[1:], clock[1:])):
            sign += "-" * (q - p - 1) + SIGNS[m2 - m]
        into[way, sign].append(clock[0])
        b["trips"].append((way, places, clock))
    for b, into in zip(branches, packed):
        b["runs"] = [[way, sign] + starts for (way, sign), starts in sorted(into.items(), key=lambda x: (-x[0][0], x[1][0], x[0][1]))]
    return lost


def typical_minutes(b):
    """Minutes between neighbours: the middle value over the trains that stop at both, or else over the trains that
    run through, their time shared out by distance."""
    n, spots = len(b["stops"]), [flat(p) for p in b["path"]]
    far = [sum(math.dist(p, q) for p, q in zip(spots[i:j], spots[i + 1:j + 1])) for i, j in zip(b["at"], b["at"][1:])]
    seen, through = [[] for _ in far], [[] for _ in far]
    for way, places, clock in b["trips"]:
        for (p, m), (q, m2) in zip(zip(places, clock), zip(places[1:], clock[1:])):
            i, j = (p, q) if way > 0 else (n - 1 - q, n - 1 - p)
            for k in range(i, j):
                (seen if j == i + 1 else through)[k].append((m2 - m) * far[k] / sum(far[i:j]))
    return [max(1, round(statistics.median(s or t))) for s, t in zip(seen, through)]


def every(day, branches):
    """Typical minutes between the line's trains toward downtown from 6 to 9 in the morning, on average over its stations.
    Each branch gets its own figure, for the stations that only this branch serves."""
    passes = collections.defaultdict(list)              # (station, next stop is nearer downtown): minutes
    for b in branches:
        n = len(b["stops"])
        core = [i for i, s in enumerate(b["stops"]) if day.name(s) in DOWNTOWN]
        b["core"] = (min(core), max(core)) if core else (n // 2, n // 2)
        for way, places, clock in b["trips"]:
            for p, m in zip(places[:-1], clock):
                i = p if way > 0 else n - 1 - p
                if 360 <= m <= 540 and (i < b["core"][0] if way > 0 else i > b["core"][1]):
                    passes[b["stops"][i], way].append(m)
    gap = {k: (max(v) - min(v)) / (len(v) - 1) for k, v in passes.items() if len(v) > 1}
    for b in branches:
        others = {s for o in branches if o is not b for s in o["stops"]}
        outer = max(2, len(b["stops"]) // 3)
        own = [s for s in b["stops"] if s not in others] or b["stops"][:outer] + b["stops"][-outer:]
        some = [g for (s, way), g in gap.items() if s in own]
        b["every"] = round(statistics.median(some)) if some else None
    return round(sum(gap.values()) / len(gap)) if gap else None


def change_times(day, at, trips):
    """[[station, from, to, minutes]] for changing trains inside a station, by group of lines. The MBTA gives a time for each
    pair of platforms, and the two directions have platforms of their own: where that matters, "Red+" and "Red-" stand for
    the trains of way 1 and -1. Where trains of a direction use several, the middle one counts."""
    busy = collections.defaultdict(collections.Counter)         # (station, group, direction): trains per platform
    for t in trips:
        for x in day.times[t]:
            busy[day.name(x[0]), family(day.trips[t]["route_id"]), day.trips[t]["direction_id"]][x[0]] += 1

    def middle(n, f, ways, g, ways2):
        times = [m for v in ways for w in ways2 for a, u in busy[n, f, v].items() for b, u2 in busy[n, g, w].items()
                 for m in [day.transfers.get((a, b))] if m is not None for _ in range(u * u2)]
        return round(statistics.median(times)) if times else None

    found = []
    for n, f in sorted({k[:2] for k in busy if k[0] in at}, key=lambda k: (at[k[0]], k[1])):
        for g in sorted({k[1] for k in busy if k[0] == n}):
            if g == f and not f.startswith("CR"):
                continue
            four = {(v, w): middle(n, f, v, g, w) for v in "01" for w in "01"}
            if len(set(four.values()) - {None}) > 1:
                found += [[at[n], f + "+-"[int(v)], g + "+-"[int(w)], m] for (v, w), m in four.items() if m is not None]
            elif f != g or middle(n, f, "01", g, "01") != RAIL:
                found.append([at[n], f, g, middle(n, f, "01", g, "01")])
    return found


def build(day, asof):
    keep = {t for t, v in day.times.items() if FIRST <= v[0][2] <= LAST}
    by_route = collections.defaultdict(list)
    for t in sorted(keep):                              # sorted, so that the same feed always gives the same file
        by_route[day.trips[t]["route_id"]].append(t)
    lines = []
    for route, r in day.routes.items():
        if not by_route[route]:
            continue
        branches = find_branches(day, route, sorted(by_route[route]))
        if not branches:
            continue
        lost = runs(day, branches, by_route[route])
        for t in lost:
            print("  left out: %s %s, %d:%02d from %s" % (r["route_long_name"], day.trips[t]["trip_headsign"],
                  *divmod(day.times[t][0][2], 60), day.name(day.times[t][0][0])))
        lines.append({"id": route, "name": r["route_long_name"], "color": "#" + r["route_color"],
                      "kind": "rail" if route.startswith("CR") else "subway", "group": family(route), "branches": branches})
    spot = lay_tracks(day, lines)

    ids = []
    for l in lines:
        for b in l["branches"]:
            ids += [s for s in b["stops"] if s not in ids]
    number = {s: i for i, s in enumerate(ids)}
    with open(next(filter(os.path.exists, TOWNS)), encoding="utf-8") as f:
        towns = json.load(f)
    stations = []
    for s in ids:
        lat, lon = position(day, s)
        near = [p for (fam, x), p in spot.items() if x == s]
        spread = max(math.dist(flat(p), flat(q)) for p in near for q in near)
        if spread < 60:                                 # on the track; big stations keep the feed's position
            lat, lon = (sum(p[k] for p in near) / len(near) for k in (0, 1))
        town = day.stops[s]["municipality"]
        if town in towns and math.dist(flat(towns[town]), flat((lat, lon))) > 16000:
            town = ""                                   # Warwick is in Rhode Island, and also a town in Massachusetts
        stations.append([day.name(s), round(lat, 5), round(lon, 5), town if town in towns else ""])
    names = [s[0] for s in stations]
    if len(set(names)) < len(names):
        sys.exit("Two stations have the same name: " + ", ".join(n for n in names if names.count(n) > 1))

    for l in lines:
        for b in l["branches"]:
            b["minutes"] = typical_minutes(b)
        l["every"] = every(day, l["branches"])

    at = {n: i for i, n in enumerate(names)}
    changes = change_times(day, at, [t for l in lines for t in by_route[l["id"]]])
    try:
        start = {"Boston": [at[n] for n in DOWNTOWN]}
        start.update((town, [at[n]]) for town, n in sorted(list(CENTER.items()) + list(SHARED.items())))
        walks = [[at[a], at[b], m] for a, b, m in WALKS]
    except KeyError as e:
        sys.exit("The feed has no station called %s any more" % e)
    many = collections.Counter(s[3] for s in stations if s[3])
    for town, n in many.items():
        if n > 1 and town not in start:
            sys.exit("%s has %d stations now; name its main one in CENTER" % (town, n))
    for town in [t for t in CENTER if many[t] < 2]:
        del start[town]

    out = []
    for l in lines:
        out.append({"id": l["id"], "name": l["name"], "color": l["color"], "kind": l["kind"], "group": l["group"], "every": l["every"],
                    "branches": [{"stops": [number[s] for s in b["stops"]], "minutes": b["minutes"], "path": encode(b["path"]),
                                  "at": b["at"], "every": b["every"], "runs": b["runs"]} for b in l["branches"]]})
    return {"asof": asof, "stations": stations, "lines": out, "walks": walks, "changes": changes, "start": start}


def write(data, path):
    """JSON with one line per station and per branch, so that changes are easy to read."""
    short = lambda v: json.dumps(v, separators=(",", ":"), ensure_ascii=False)
    text = ['{"asof":%s,"stations":[' % short(data["asof"]), ",\n".join(short(s) for s in data["stations"]), '],\n"lines":[']
    text.append(",\n".join(short({k: v for k, v in l.items() if k != "branches"})[:-1] + ',"branches":[\n'
                           + ",\n".join(short(b) for b in l["branches"]) + "]}" for l in data["lines"]))
    text.append('],\n"walks":%s,\n"changes":%s,\n"start":%s}\n' % tuple(short(data[k]) for k in ("walks", "changes", "start")))
    text = "".join(text)
    assert json.loads(text) == data
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return len(text.encode())


if __name__ == "__main__":
    if len(sys.argv) < 2 or not re.match(r"\d{4}-\d\d-\d\d$", sys.argv[1]):
        sys.exit(__doc__)
    date = datetime.date(*map(int, sys.argv[1].split("-")))
    path = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "dl", "MBTA_GTFS.zip")
    if len(sys.argv) < 3:
        fetch(path)                                     # always anew: an old feed doesn't know the new timetable
    day = Day(path, date)
    print("Feed:", day.version, "| day:", date.strftime("%A, %B %d, %Y"), "|", len(day.trips), "trains")
    if not day.trips or day.holiday or date.weekday() > 4:
        sys.exit("Choose another day: %s" % (day.holiday or "no weekday trains in the feed"))
    if day.unusual:
        print("  careful, the MBTA calls some of this day's timetables unusual:", ", ".join(day.unusual))
    data = build(day, date.strftime("%Y-%m"))
    size = write(data, os.path.join(HERE, "..", "site", "trains.json"))
    print("trains.json: %d KB, %d stations, %d lines, %d branches" % (round(size / 1024), len(data["stations"]), len(data["lines"]),
                                                                    sum(len(l["branches"]) for l in data["lines"])))
