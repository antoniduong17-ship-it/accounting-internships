"""Which of the site's four areas a place is in.

The site covers the Boston area, the rest of Massachusetts, New York City and
Chicago. "Boston area" means a Massachusetts town within COMMUTE miles of
downtown Boston. site/towns.json has every Massachusetts town's position, from
the US Census Bureau's 2023 Gazetteer; the page uses the same file for
distances.
"""
import json
import math
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "..", "site", "towns.json"), encoding="utf-8") as f:
    TOWNS = json.load(f)

COMMUTE = 30        # miles in a straight line, about an hour by train or car
AREAS = ("boston", "mass", "nyc", "chicago")
STATE = {"boston": "MA", "mass": "MA", "nyc": "NY", "chicago": "IL"}

# Neighborhoods, villages and older spellings, by the town they belong to.
PARTS = {
    "Boston": "Allston|Brighton|Back Bay|Beacon Hill|Charlestown|Chinatown|Dorchester|Downtown Boston|East Boston|Fenway"
              "|Hyde Park|Jamaica Plain|Mattapan|Mission Hill|North End|Roslindale|Roxbury|Seaport|Seaport District"
              "|South Boston|South End|West End|West Roxbury|Greater Boston|Boston Metro|Metro Boston|Boston Area",
    "Cambridge": "Kendall Square|Harvard Square|East Cambridge|North Cambridge",
    "Somerville": "Assembly Row|Assembly Square",
    "Newton": "Newton Centre|Newton Center|Newtonville|West Newton|Auburndale|Waban|Newton Highlands|Newton Upper Falls"
              "|Newton Lower Falls|Chestnut Hill|Nonantum",
    "Quincy": "North Quincy|Quincy Center|Marina Bay", "Weymouth": "South Weymouth|North Weymouth|East Weymouth",
    "Braintree": "South Braintree|East Braintree", "Needham": "Needham Heights", "Wellesley": "Wellesley Hills",
    "Walpole": "East Walpole|South Walpole", "Natick": "South Natick", "Billerica": "North Billerica|East Billerica",
    "Chelmsford": "North Chelmsford|South Chelmsford", "Bedford": "Hanscom AFB|Hanscom Air Force Base",
    "Foxborough": "Foxboro", "Marlborough": "Marlboro", "Southborough": "Southboro", "Westborough": "Westboro",
    "Northborough": "Northboro", "Tyngsborough": "Tyngsboro", "Boxborough": "Boxboro", "Middleborough": "Middleboro",
    "North Attleborough": "North Attleboro|Attleboro Falls", "Attleboro": "Attleborough", "Manchester-by-the-Sea": "Manchester",
    "Barnstable": "Hyannis|Centerville|Osterville", "Falmouth": "Woods Hole", "Bourne": "Pocasset|Buzzards Bay",
    "Easton": "North Easton|South Easton", "Dartmouth": "North Dartmouth|South Dartmouth",
}
TOWN = {name.lower(): name for name in TOWNS}
TOWN.update((part.lower(), town) for town, parts in PARTS.items() for part in parts.split("|"))

# "Times Square Tower New York" and "New York One Penn Plaza" are in the city; New York Mills is not.
NEW_YORK = re.compile(r"(?:.+ )?(?:new york(?: city)?(?: (?!mills).+)?|nyc|manhattan)$|midtown$", re.I)
# "River North Chicago" is in the city; West Chicago and North Chicago are towns of their own.
CHICAGO = re.compile(r"(?!(?:east|west|north) chicago$)(?:.+ )?chicago(?:land| loop)?$", re.I)
BOROUGH = {name.lower(): borough for borough, names in {
    "Brooklyn": "Brooklyn", "Bronx": "Bronx|The Bronx", "Staten Island": "Staten Island",
    "Queens": "Queens|Long Island City|Astoria|Flushing|Jamaica|Forest Hills|Rego Park|Elmhurst|Maspeth|College Point",
}.items() for name in names.split("|")}


def miles(a, b):
    """Straight-line miles between two [latitude, longitude] points."""
    lat1, lon1, lat2, lon2 = (math.radians(v) for v in (*a[:2], *b[:2]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 7917.5 * math.asin(math.sqrt(h))


def known(name, names):
    """'Marlborough' from 'Support Center Marlborough', and 'Boston' from 'Boston Seaport'."""
    words = name.lower().split()
    for n in range(len(words), 0, -1):
        for part in (" ".join(words[-n:]), " ".join(words[:n])):
            if part in names:
                return names[part]
    return ""


def settle(place):
    """One name per town: 'Chestnut Hill, MA' is Newton and 'Manhattan, NY' is New York City."""
    city, _, state = place.rpartition(", ")
    if state == "MA" and known(city, TOWN):
        return known(city, TOWN) + ", MA"
    if state == "NY" and NEW_YORK.match(city):
        return "New York City, NY"
    if state == "NY" and known(city, BOROUGH):
        return known(city, BOROUGH) + ", NY"
    if state == "IL" and CHICAGO.match(city):
        return "Chicago, IL"
    return place


def area(place):
    """'boston', 'mass', 'nyc', 'chicago', or '' for anywhere else. Expects a settled place."""
    city, _, state = place.rpartition(", ")
    if state == "MA":
        return "boston" if city in TOWNS and miles(TOWNS[city], TOWNS["Boston"]) <= COMMUTE else "mass"
    if place == "Massachusetts":
        return "mass"
    if state == "NY" and (city == "New York City" or city in BOROUGH.values()):
        return "nyc"
    return "chicago" if place == "Chicago, IL" else ""


def spots(places):
    """{'boston': ['Boston, MA', 'Braintree, MA'], 'nyc': [...]}: the places that fall in the site's areas."""
    found = {a: [p for p in places if area(p) == a] for a in AREAS}
    return {a: some for a, some in found.items() if some}
