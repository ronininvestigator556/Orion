"""Builds Orion's Extracts: small files of places for one Layer each, taken from
OpenStreetMap.

OpenStreetMap's query service must not be used as the backend of an app, so Orion
never queries it. This script does, a few dozen times, from a scheduled job in the
repository (see .github/workflows/extracts.yml), and the job publishes what it writes.
Every copy of Orion downloads those files instead.

The data is (c) OpenStreetMap contributors and stays under the Open Database Licence.

Run with Python 3 and nothing else installed:

    python3 tools/make_extracts.py <folder to write to> [layer ...]

With no layer named, every Extract is built. An Extract that cannot be built is
reported and the rest are still built; the script then ends with an error. Set
ORION_EXTRACTS_CONTACT to an address or page where the query services' operators can
reach whoever runs the job.

Each Extract is a text file of tab-separated lines. The first names the format, its
version, the layer, the day it was built and how many places follow. Every other
line is one place: its OpenStreetMap id, latitude, longitude, class, name, details
as `Label=value` pairs separated by `|`, a size (a number whose meaning belongs to
the layer, such as megawatts; often empty) and, for a route such as a pipeline, its
line. A line is written the way web maps encode polylines, to four decimal places,
which keeps a point to about four characters.
"""

import datetime
import http.client
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

# Public query services, tried in turn. ORION_OVERPASS_ENDPOINT names others to use
# instead, separated by commas. The first is the main one; it is often at capacity,
# and the second, run by VK Maps, has answered when it was.
ENDPOINTS = [
    address.strip()
    for address in os.environ.get(
        "ORION_OVERPASS_ENDPOINT",
        "https://overpass-api.de/api/interpreter,"
        "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    ).split(",")
    if address.strip()
]
# A query every service turns away is tried again after each of these waits, in
# seconds, before the Extract is given up on.
RETRY_WAITS = (60, 120, 240, 480)
# Seconds a query service may spend on one query. This script waits a minute longer
# than that before taking a service that has gone quiet for one that will not answer.
QUERY_SECONDS = 600
# A pause between queries, out of courtesy to a free public service.
PAUSE_SECONDS = 20


def first(tags, *keys):
    """The value of the first of `keys` that the place is tagged with."""
    for key in keys:
        value = tags.get(key, "").strip()
        if value:
            return value
    return ""


def camera(tags):
    maker = first(tags, "manufacturer", "brand", "camera:manufacturer")
    operator = first(tags, "operator")
    known = " ".join((maker, operator, first(tags, "name"))).lower()
    if "flock" in known:
        kind, maker = 0, maker or "Flock Safety"
    elif maker:
        kind = 1
    else:
        kind = 2
    name = "Licence plate camera"
    if operator:
        name += f", {operator}"
    return kind, name, [
        ("Operator", operator),
        ("Maker", maker),
        ("Model", first(tags, "model", "camera:model")),
        ("Facing", first(tags, "direction", "camera:direction")),
        ("Mounted on", first(tags, "camera:mount", "support")),
        ("Watches", first(tags, "surveillance:zone", "surveillance")),
    ]


def data_centre(tags):
    operator = first(tags, "operator", "owner")
    name = first(tags, "name", "name:en") or (f"Data centre, {operator}" if operator else "Data centre")
    return 0, name, [
        ("Operator", operator),
        ("Place", first(tags, "addr:city", "addr:place")),
        ("Opened", first(tags, "start_date")),
        ("Website", first(tags, "website", "contact:website")),
    ]


def platform(tags):
    operator = first(tags, "operator", "owner")
    name = first(tags, "name", "name:en", "ref") or "Offshore platform"
    return 0, name, [
        ("Operator", operator),
        ("Produces", first(tags, "product", "substance", "resource")),
        ("Kind", first(tags, "platform:type", "offshore_platform", "description")),
        ("Opened", first(tags, "start_date")),
    ]


def megawatts(text):
    """Reads a capacity such as `500 MW`, `1.2 GW` or `250 kW` as megawatts."""
    parts = text.replace(",", ".").split()
    if not parts:
        return None
    try:
        number = float(parts[0])
    except ValueError:
        return None
    unit = parts[1].lower() if len(parts) > 1 else "w"
    scale = {"gw": 1000.0, "mw": 1.0, "kw": 0.001, "w": 0.000001}.get(unit)
    return None if scale is None else number * scale


# How OpenStreetMap's words for what a plant runs on map to Orion's classes.
PLANT_FUELS = {
    "solar": (0, "Solar"), "wind": (1, "Wind"), "hydro": (2, "Hydro"),
    "gas": (3, "Gas"), "coal": (4, "Coal"), "oil": (5, "Oil"), "diesel": (5, "Oil"),
    "nuclear": (6, "Nuclear"), "biomass": (7, "Biomass or waste"),
    "biogas": (7, "Biomass or waste"), "biofuel": (7, "Biomass or waste"),
    "waste": (7, "Biomass or waste"), "geothermal": (8, "Geothermal"),
}


def power_plant(tags):
    source = first(tags, "plant:source").split(";")[0].strip().lower()
    kind, fuel = PLANT_FUELS.get(source, (9, ""))
    capacity = megawatts(first(tags, "plant:output:electricity"))
    name = first(tags, "name", "name:en") or (f"{fuel} power plant" if fuel else "Power plant")
    return kind, name, [
        ("Runs on", fuel or first(tags, "plant:source")),
        ("Capacity", f"{capacity:g} MW" if capacity else ""),
        ("Operator", first(tags, "operator", "owner")),
        ("Method", first(tags, "plant:method")),
        ("Opened", first(tags, "start_date")),
    ], capacity


# What is dug, by Orion's classes. Anything else named is "another mineral".
MINE_RESOURCES = {
    "coal": 0, "lignite": 0, "iron_ore": 1, "iron": 1, "copper": 2, "gold": 3, "silver": 3,
    "platinum": 3, "diamond": 3, "lithium": 4,
    "sand": 6, "gravel": 6, "stone": 6, "limestone": 6, "clay": 6, "granite": 6, "marble": 6,
    "basalt": 6, "sandstone": 6, "aggregate": 6, "chalk": 6, "slate": 6, "dolomite": 6,
    "gypsum": 6, "peat": 6, "rock": 6,
}


def mine(tags):
    resource = first(tags, "resource").split(";")[0].strip().lower()
    kind = MINE_RESOURCES.get(resource, 5 if resource else 7)
    what = resource.replace("_", " ")
    label = "Mine shaft" if tags.get("man_made") == "mineshaft" else "Mine or quarry"
    name = first(tags, "name", "name:en") or (f"{label}, {what}" if what else label)
    return kind, name, [
        ("Kind", label),
        ("Digs", what),
        ("Operator", first(tags, "operator", "owner")),
        ("Opened", first(tags, "start_date")),
    ]


def oil_and_gas_site(tags):
    refinery = tags.get("industrial") == "refinery"
    terminal = tags.get("industrial") in ("oil_terminal", "lng_terminal")
    label = "Refinery" if refinery else "Terminal" if terminal else "Oil or gas site"
    name = first(tags, "name", "name:en") or label
    return 0 if refinery else 1, name, [
        ("Kind", label),
        ("Operator", first(tags, "operator", "owner")),
        ("Handles", first(tags, "product", "substance", "content")),
    ]


def dam(tags):
    return 0, first(tags, "name", "name:en") or "Dam", [
        ("Height", first(tags, "height")),
        ("Operator", first(tags, "operator", "owner")),
        ("Opened", first(tags, "start_date")),
    ]


# What a pipeline carries, by Orion's classes.
PIPELINE_SUBSTANCES = {
    "gas": 0, "natural_gas": 0, "lng": 0, "cng": 0,
    "oil": 1, "crude_oil": 1, "petroleum": 1,
    "fuel": 2, "refined_products": 2, "ngl": 2, "hydrocarbons": 2,
}


def pipeline(tags):
    substance = first(tags, "substance", "type").split(";")[0].strip().lower()
    kind = PIPELINE_SUBSTANCES.get(substance, 2)
    what = substance.replace("_", " ")
    name = first(tags, "name", "name:en") or (f"Pipeline, {what}" if what else "Pipeline")
    return kind, name, [
        ("Carries", what),
        ("Operator", first(tags, "operator", "owner")),
        ("Diameter", first(tags, "diameter")),
        ("Laid", first(tags, "location")),
    ]


def address(tags):
    """A place's street address as far as it is recorded, on one line."""
    street = " ".join(part for part in (first(tags, "addr:housenumber"), first(tags, "addr:street")) if part)
    town = first(tags, "addr:city", "addr:town", "addr:village", "addr:place")
    return ", ".join(part for part in (street or first(tags, "addr:full"), town) if part)


def in_english(tags):
    """The place's name in English, where it has one that differs from its own name."""
    english = first(tags, "name:en")
    return english if english and english != first(tags, "name") else ""


def reach(tags, website=True):
    """How to find and reach a place: the rows every Emergency Service ends with."""
    return [
        ("Address", address(tags)),
        ("Phone", first(tags, "phone", "contact:phone")),
        ("Website", first(tags, "website", "contact:website") if website else ""),
        ("Opening hours", first(tags, "opening_hours")),
    ]


def always_open(tags):
    return first(tags, "opening_hours").replace(" ", "") == "24/7"


def words(text):
    """A tag's value as words: `consulate_general;visa` reads `consulate general, visa`."""
    return ", ".join(part.strip().replace("_", " ") for part in text.split(";") if part.strip())


def hospital(tags):
    emergency = first(tags, "emergency").lower()
    kind, says = {"yes": (0, "Yes"), "no": (2, "No")}.get(emergency, (1, "Not recorded"))
    return kind, first(tags, "name", "name:en") or "Hospital", [
        ("Emergency department", says),
        ("In English", in_english(tags)),
        ("Operator", first(tags, "operator")),
        ("Speciality", words(first(tags, "healthcare:speciality"))),
        ("Beds", first(tags, "beds")),
        *reach(tags),
    ]


def station(label):
    """Describes a police, fire or ambulance station, which differ only in what they are called."""

    def describe(tags):
        return 0, first(tags, "name", "name:en") or label, [
            ("In English", in_english(tags)),
            ("Operator", first(tags, "operator")),
            *reach(tags),
        ]

    return describe


def read_countries():
    """The names of countries by their two-letter codes, from the table Orion carries."""
    table = Path(__file__).resolve().parent.parent / "crates" / "orion-data" / "data" / "countries.tsv"
    names = {}
    for line in table.read_text(encoding="utf-8").splitlines():
        fields = line.split("\t")
        if len(fields) >= 3 and not line.startswith("#"):
            # The short form is what a post is named with: "Embassy of the United States".
            names[fields[0]] = fields[2].removesuffix(" of America")
    return names


COUNTRIES = read_countries()
# Finds the countries spoken of in a name, longest first so that a country whose name
# holds another's is found whole.
COUNTRY_NAMES = re.compile(
    r"\b(" + "|".join(re.escape(name.lower()) for name in sorted(COUNTRIES.values(), key=len, reverse=True)) + r")\b"
)
# What OpenStreetMap calls each kind of diplomatic post, by Orion's classes.
POST_KINDS = {"embassy": (0, "Embassy"), "consulate": (1, "Consulate")}


# Words that mark a post as where a diplomat lives. Those are homes, and are left out
# (ADR 0002).
RESIDENCES = ("residence", "residential", "résidence", "residencia", "residenz", "residência")


def finer_kind(value):
    """What kind of embassy or consulate a post is, such as `consulate general`, where
    its tag says so in OpenStreetMap's own keywords and not in free text."""
    for part in value.split(";"):
        part = part.strip()
        if part and part not in ("yes", "no") and part.replace("_", "").isascii() and part.replace("_", "").islower():
            return part.replace("_", " ").capitalize()
    return ""


def diplomatic_post(tags):
    post = first(tags, "diplomatic") or ("embassy" if tags.get("amenity") == "embassy" else "")
    kind, label = POST_KINDS.get(post, (2, "Diplomatic post"))
    finer = finer_kind(first(tags, post) if kind != 2 else post)
    name = first(tags, "name", "name:en")
    said = " ".join((post, finer, name, first(tags, "name:en"))).lower()
    if any(word in said for word in RESIDENCES):
        return None
    # Several countries share some posts; each is named.
    senders = [
        COUNTRIES.get(code.strip().upper(), code.strip())
        for code in first(tags, "country").split(";")
        if code.strip()
    ]
    # The tag is meant for the country a post speaks for, but some mappers put the
    # country it stands in. A name that speaks of other countries and not that one
    # gives the mistake away, and then nothing is said of whom the post represents.
    named = {country.lower() for country in COUNTRY_NAMES.findall(said)}
    if named and not named & {country.lower() for country in senders}:
        senders = []
    represents = ", ".join(senders)
    if not name:
        name = f"{label}, {represents}" if represents else label
    elif represents and senders[0].lower() not in name.lower():
        # So that a search for a country finds its posts whatever language they are named in.
        name = f"{name} ({represents})"
    return kind, name, [
        ("Kind", finer or label),
        ("Represents", represents),
        ("In English", in_english(tags)),
        *reach(tags),
    ]


def vet(tags):
    around_the_clock = always_open(tags)
    takes_emergencies = first(tags, "emergency").lower() == "yes"
    says = "Open around the clock" if around_the_clock else "Marked as taking emergencies" if takes_emergencies else ""
    return 0 if says else 1, first(tags, "name", "name:en") or "Vet", [
        ("Emergencies", says),
        *reach(tags),
    ]


def pharmacy(tags):
    dispensing = {"yes": "Yes", "no": "No"}.get(first(tags, "dispensing").lower(), "")
    name = first(tags, "name", "name:en", "brand", "operator") or "Pharmacy"
    return 0 if always_open(tags) else 1, name, [
        ("Dispenses prescriptions", dispensing),
        *reach(tags, website=False),
    ]


# Who may use a defibrillator, by Orion's classes.
DEFIBRILLATOR_ACCESS = {
    "yes": (0, "Anyone"), "public": (0, "Anyone"), "permissive": (0, "Anyone"),
    "customers": (2, "Customers only"), "private": (2, "Private"), "no": (2, "Private"),
    "employees": (2, "Staff only"),
}


def defibrillator(tags):
    kind, access = DEFIBRILLATOR_ACCESS.get(first(tags, "access").lower(), (1, ""))
    indoors = {"yes": "Yes", "no": "No"}.get(first(tags, "indoor").lower(), "")
    return kind, first(tags, "name") or "Defibrillator", [
        ("Where", first(tags, "defibrillator:location:en", "defibrillator:location")),
        ("Indoors", indoors),
        ("Who may use it", access),
        ("Kept by", first(tags, "operator")),
        ("Opening hours", first(tags, "opening_hours")),
        ("Phone", first(tags, "emergency:phone", "phone", "contact:phone")),
    ]


MILITARY_KINDS = {"base": (0, "Military base"), "airfield": (1, "Military airfield"), "naval_base": (2, "Naval base")}


def military(tags):
    kind, label = MILITARY_KINDS.get(tags.get("military", ""), (0, "Military base"))
    name = first(tags, "name", "name:en") or label
    return kind, name, [
        ("Kind", label),
        ("Operator", first(tags, "operator")),
        ("Branch", first(tags, "military_service", "military:branch")),
    ]


# Each Extract: the file's name, the query that finds its places, and the function
# that turns a place's tags into a class, a name and details.
EXTRACTS = {
    "cameras": (
        'nwr["man_made"="surveillance"]["surveillance:type"="ALPR"];',
        camera,
    ),
    "data_centres": (
        'nwr["telecom"="data_center"];nwr["building"="data_center"];',
        data_centre,
    ),
    "offshore_platforms": (
        'nwr["man_made"="offshore_platform"];',
        platform,
    ),
    "military_sites": (
        'nwr["military"~"^(base|airfield|naval_base)$"];',
        military,
    ),
    "power_plants": (
        'nwr["power"="plant"];',
        power_plant,
    ),
    "mines": (
        'nwr["landuse"="quarry"]["resource"];nwr["man_made"="mineshaft"]["resource"];'
        'nwr["industrial"="mine"];',
        mine,
    ),
    # Every refinery and terminal, and other oil and gas sites only where they have a
    # name: unnamed ones are well pads by the hundred thousand.
    "oil_and_gas_sites": (
        'nwr["industrial"~"^(refinery|oil_terminal|lng_terminal)$"];'
        'nwr["industrial"~"^(oil|gas)$"]["name"];',
        oil_and_gas_site,
    ),
    # Named dams of some note: ones whose height is recorded or that have an entry in
    # Wikidata. Every named dam would be eighty thousand, most of them farm ponds.
    "dams": (
        'nwr["waterway"="dam"]["name"]["height"];nwr["waterway"="dam"]["name"]["wikidata"];',
        dam,
    ),
    "pipelines": (
        'way["man_made"="pipeline"]'
        '["substance"~"^(gas|natural_gas|lng|cng|oil|crude_oil|petroleum|fuel|refined_products|ngl|hydrocarbons)$"];',
        pipeline,
    ),
    # Emergency Services. Each is every place of its kind that anyone has mapped.
    "hospitals": ('nwr["amenity"="hospital"];', hospital),
    "police_stations": ('nwr["amenity"="police"];', station("Police station")),
    "fire_stations": ('nwr["amenity"="fire_station"];', station("Fire station")),
    "ambulance_stations": ('nwr["emergency"="ambulance_station"];', station("Ambulance station")),
    # `amenity=embassy` is the older way of mapping one, still on some.
    "diplomatic_posts": ('nwr["office"="diplomatic"];nwr["amenity"="embassy"];', diplomatic_post),
    "vets": ('nwr["amenity"="veterinary"];', vet),
    "pharmacies": ('nwr["amenity"="pharmacy"];', pharmacy),
    "defibrillators": ('nwr["emergency"="defibrillator"];', defibrillator),
}

# Extracts of a hundred thousand places and more. Asked for whole, they take a query
# service longer than it allows on a busy day, so they are asked for in bands of
# longitude, west to east, narrowest across Europe where the most is mapped.
IN_BANDS = {"hospitals", "police_stations", "fire_stations", "pharmacies", "defibrillators"}
BANDS = ((-180, -30), (-30, 5), (5, 15), (15, 45), (45, 180))

# Extracts whose places are routes: their lines are fetched and kept.
ROUTES = {"pipelines"}
# How far, in degrees, a route's line may be straightened to save space: about 50 m.
ROUTE_TOLERANCE = 0.0005


def clean(text):
    """Text safe to put in one field: no tabs, line ends or the separators used inside it."""
    return " ".join(str(text).replace("|", "/").replace("=", ":").split())[:200]


def simplify(points, tolerance):
    """Drops the points a line can do without, never straying more than `tolerance`."""
    if len(points) <= 2:
        return points
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    spans = [(0, len(points) - 1)]
    while spans:
        start, end = spans.pop()
        (ax, ay), (bx, by) = points[start], points[end]
        dx, dy = bx - ax, by - ay
        length_squared = dx * dx + dy * dy
        farthest, at = 0.0, start
        for index in range(start + 1, end):
            px, py = points[index]
            t = 0.0 if length_squared == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length_squared))
            distance = ((px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2) ** 0.5
            if distance > farthest:
                farthest, at = distance, index
        if farthest > tolerance:
            keep[at] = True
            spans.append((start, at))
            spans.append((at, end))
    return [point for point, kept in zip(points, keep) if kept]


def encode_line(points):
    """Writes (latitude, longitude) points as an encoded polyline to four decimal places."""
    text = []
    previous = (0, 0)
    for latitude, longitude in points:
        current = (round(latitude * 10_000), round(longitude * 10_000))
        for now, before in zip(current, previous):
            value = (now - before) << 1
            if value < 0:
                value = ~value
            while value >= 0x20:
                text.append(chr((0x20 | (value & 0x1F)) + 63))
                value >>= 5
            text.append(chr(value + 63))
        previous = current
    return "".join(text)


class CutShort(Exception):
    """A query service ran out of time or room and answered with part of what was asked."""


def whole_answer(document):
    """The places in a query service's answer, unless it says the answer was cut short.

    A service that runs out of time sends what it had found so far, with a remark. Taking
    that for the whole answer would publish a Layer with half its places gone.
    """
    if document.get("remark"):
        raise CutShort(" ".join(str(document["remark"]).split()))
    return document["elements"]


def query_text(selection, with_lines=False, band=None):
    """The query for every place a selection matches, with a point for each, or its
    whole line when `with_lines` is set; within `band`, a west and an east longitude,
    when one is given."""
    shape = "geom" if with_lines else "center"
    within = f"[bbox:-90,{band[0]},90,{band[1]}]" if band else ""
    return f"[out:json][timeout:{QUERY_SECONDS}]{within};({selection});out {shape} tags qt;"


def query(selection, with_lines=False, band=None):
    """Asks the query services, in turn and again after a wait, until one answers in full."""
    text = query_text(selection, with_lines, band)
    contact = os.environ.get("ORION_EXTRACTS_CONTACT", "").strip()
    agent = "orion-extracts/1" + (f" ({contact})" if contact else "")
    for wait in (*RETRY_WAITS, None):
        for endpoint in ENDPOINTS:
            request = urllib.request.Request(
                endpoint,
                data=urllib.parse.urlencode({"data": text}).encode(),
                headers={"User-Agent": agent},
            )
            host = urllib.parse.urlsplit(endpoint).netloc
            try:
                with urllib.request.urlopen(request, timeout=QUERY_SECONDS + 60) as response:
                    return whole_answer(json.load(response))
            # OSError takes in a refusal, a timeout and a dropped connection; the other
            # two are an answer that broke off part way through being read.
            except (OSError, http.client.HTTPException, json.JSONDecodeError) as error:
                print(f"{host} did not answer ({error})", flush=True)
            except CutShort as error:
                print(f"{host} gave up part way ({error})", flush=True)
        if wait is None:
            raise RuntimeError("no query service answered in full")
        print(f"trying again in {wait} s", flush=True)
        time.sleep(wait)


def places(layer, selection):
    """Every place of an Extract, asked for in one query, or band by band if it is large."""
    if layer not in IN_BANDS:
        yield from query(selection, with_lines=layer in ROUTES)
        return
    for number, band in enumerate(BANDS):
        if number:
            time.sleep(PAUSE_SECONDS)
        # A place that lies across two bands comes back in both, and is kept once.
        yield from query(selection, band=band)


def build(layer, folder):
    selection, describe = EXTRACTS[layer]
    lines = {}
    for element in places(layer, selection):
        line = ""
        point = element.get("center", element)
        if layer in ROUTES:
            route = [(node["lat"], node["lon"]) for node in element.get("geometry", []) if node]
            route = simplify(route, ROUTE_TOLERANCE)
            if len(route) < 2:
                continue
            line = encode_line(route)
            middle = route[len(route) // 2]
            point = {"lat": middle[0], "lon": middle[1]}
        if "lat" not in point or "lon" not in point:
            continue
        identity = f"{element['type'][0]}{element['id']}"
        described = describe(element.get("tags", {}))
        # A place the Layer is not to show, such as somebody's home.
        if described is None:
            continue
        kind, name, details, *size = described
        pairs = "|".join(f"{label}={clean(value)}" for label, value in details if value)
        size = f"{size[0]:g}" if size and size[0] else ""
        lines[identity] = (
            f"{identity}\t{point['lat']:.5f}\t{point['lon']:.5f}\t{kind}\t{clean(name)}\t{pairs}"
            f"\t{size}\t{line}\n"
        )
    if not lines:
        raise RuntimeError(f"the query for {layer} found nothing, which cannot be right")
    today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    heading = f"#orion-extract\t1\t{layer}\t{today}\t{len(lines)}\n"
    # Written beside the final name and renamed, so a failed run leaves no half file.
    partial = folder / f"{layer}.tsv.partial"
    partial.write_text(heading + "".join(lines.values()), encoding="utf-8")
    partial.replace(folder / f"{layer}.tsv")
    print(f"{layer}: {len(lines)} places", flush=True)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    layers = sys.argv[2:] or list(EXTRACTS)
    unknown = [layer for layer in layers if layer not in EXTRACTS]
    if unknown:
        sys.exit(f"no such Extract: {', '.join(unknown)}; there are {', '.join(EXTRACTS)}")
    failed = []
    for number, layer in enumerate(layers):
        if number:
            time.sleep(PAUSE_SECONDS)
        # One Extract failing must not cost the others: the ones built are still
        # worth publishing, and the old copy of the failed one stays in place.
        try:
            build(layer, folder)
        except Exception as error:  # noqa: BLE001 - anything at all, and carry on
            print(f"{layer}: failed ({error})", flush=True)
            failed.append(layer)
    if failed:
        sys.exit(f"not built: {', '.join(failed)}")


if __name__ == "__main__":
    main()
