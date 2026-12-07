"""Tests for make_extracts.py. Run with: python3 -m unittest discover tools"""

import contextlib
import http.client
import io
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import make_extracts as extracts  # noqa: E402


def rows(details):
    """The details that have something to say, as the Extract would carry them."""
    return {label: value for label, value in details if value}


class EmergencyServices(unittest.TestCase):
    def test_a_hospital_says_whether_it_takes_emergencies_only_when_that_is_recorded(self):
        kind, name, details = extracts.hospital(
            {
                "amenity": "hospital",
                "name": "Hôpital Lariboisière",
                "name:en": "Lariboisière Hospital",
                "emergency": "yes",
                "addr:housenumber": "2",
                "addr:street": "Rue Ambroise Paré",
                "addr:city": "Paris",
                "contact:phone": "+33 1 49 95 65 65",
                "healthcare:speciality": "emergency;cardiology",
            }
        )
        self.assertEqual((kind, name), (0, "Hôpital Lariboisière"))
        self.assertEqual(
            rows(details),
            {
                "Emergency department": "Yes",
                "In English": "Lariboisière Hospital",
                "Speciality": "emergency, cardiology",
                "Address": "2 Rue Ambroise Paré, Paris",
                "Phone": "+33 1 49 95 65 65",
            },
        )
        kind, name, details = extracts.hospital({"amenity": "hospital"})
        self.assertEqual((kind, name), (1, "Hospital"))
        self.assertEqual(rows(details), {"Emergency department": "Not recorded"})
        self.assertEqual(extracts.hospital({"emergency": "no"})[0], 2)

    def test_stations_are_named_for_what_they_are_when_they_have_no_name(self):
        police = extracts.EXTRACTS["police_stations"][1]
        self.assertEqual(police({})[:2], (0, "Police station"))
        kind, name, details = police({"name": "Polizeirevier 14", "operator": "Polizei Hamburg", "opening_hours": "24/7"})
        self.assertEqual((kind, name), (0, "Polizeirevier 14"))
        self.assertEqual(rows(details), {"Operator": "Polizei Hamburg", "Opening hours": "24/7"})
        self.assertEqual(extracts.EXTRACTS["fire_stations"][1]({})[1], "Fire station")
        self.assertEqual(extracts.EXTRACTS["ambulance_stations"][1]({})[1], "Ambulance station")

    def test_a_diplomatic_post_says_what_it_is_and_whom_it_represents(self):
        kind, name, details = extracts.diplomatic_post(
            {"office": "diplomatic", "diplomatic": "embassy", "country": "US", "name": "Embassy of the United States"}
        )
        self.assertEqual((kind, name), (0, "Embassy of the United States"))
        self.assertEqual(rows(details), {"Kind": "Embassy", "Represents": "United States"})

        kind, name, details = extracts.diplomatic_post(
            {"office": "diplomatic", "diplomatic": "consulate", "consulate": "consulate_general", "country": "fr"}
        )
        self.assertEqual((kind, name), (1, "Consulate, France"))
        self.assertEqual(rows(details)["Kind"], "Consulate general")

        # The older tag, a post of another kind, and a country the table lacks.
        self.assertEqual(extracts.diplomatic_post({"amenity": "embassy"})[:2], (0, "Embassy"))
        kind, name, details = extracts.diplomatic_post({"diplomatic": "liaison", "country": "XX;DE"})
        self.assertEqual((kind, name), (2, "Diplomatic post, XX, Germany"))
        self.assertEqual(rows(details)["Kind"], "Liaison")

    def test_a_post_named_in_another_language_can_still_be_found_by_its_country(self):
        french = {"diplomatic": "embassy", "country": "US", "name": "Ambassade des États-Unis"}
        self.assertEqual(extracts.diplomatic_post(french)[1], "Ambassade des États-Unis (United States)")
        # Search reads the name alone, so an English name elsewhere does not excuse it.
        french["name:en"] = "Embassy of the United States"
        self.assertEqual(extracts.diplomatic_post(french)[1], "Ambassade des États-Unis (United States)")
        self.assertEqual(
            extracts.diplomatic_post({"diplomatic": "embassy", "country": "US", "name": "Embassy of the United States"})[1],
            "Embassy of the United States",
        )
        # Never when the country is unknown.
        self.assertEqual(extracts.diplomatic_post({"diplomatic": "embassy", "name": "Embajada"})[1], "Embajada")

    def test_a_country_tag_that_names_where_the_post_stands_is_not_believed(self):
        # Japan's consulate in Denver, tagged with the country it is in.
        kind, name, details = extracts.diplomatic_post(
            {"diplomatic": "consulate", "country": "US", "name": "Consulate General of Japan in Denver"}
        )
        self.assertEqual(name, "Consulate General of Japan in Denver")
        self.assertNotIn("Represents", rows(details))
        # A name that speaks of both countries, or of none, leaves the tag standing.
        both = {"diplomatic": "embassy", "country": "US", "name": "Embassy of the United States in Mexico"}
        self.assertEqual(rows(extracts.diplomatic_post(both)[2])["Represents"], "United States")
        british = {"diplomatic": "embassy", "country": "GB", "name": "British Embassy"}
        self.assertEqual(extracts.diplomatic_post(british)[1], "British Embassy (United Kingdom)")
        # Nigeria is not Niger.
        niger = {"diplomatic": "embassy", "country": "NE", "name": "Embassy of Nigeria"}
        self.assertNotIn("Represents", rows(extracts.diplomatic_post(niger)[2]))

    def test_a_kind_written_as_free_text_is_not_passed_on(self):
        kind_of = lambda tags: rows(extracts.diplomatic_post(tags)[2])["Kind"]  # noqa: E731
        self.assertEqual(kind_of({"diplomatic": "embassy", "embassy": "yes;mission"}), "Mission")
        self.assertEqual(kind_of({"diplomatic": "embassy", "embassy": "Embassy of Indonesia"}), "Embassy")
        self.assertEqual(kind_of({"diplomatic": "consulate", "consulate": "honorary_consul"}), "Honorary consul")

    def test_where_a_diplomat_lives_is_left_out(self):
        for tags in (
            {"diplomatic": "embassy", "embassy": "residence", "country": "US"},
            {"diplomatic": "ambassadors_residence"},
            {"diplomatic": "embassy", "name": "Residence of the Ambassador of Japan"},
            {"diplomatic": "embassy", "name": "Résidence de France"},
        ):
            self.assertIsNone(extracts.diplomatic_post(tags), tags)

    def test_vets_and_pharmacies_stand_out_when_open_around_the_clock(self):
        self.assertEqual(extracts.vet({"opening_hours": "24/7"})[0], 0)
        self.assertEqual(rows(extracts.vet({"opening_hours": "24/7"})[2])["Emergencies"], "Open around the clock")
        self.assertEqual(rows(extracts.vet({"emergency": "yes"})[2])["Emergencies"], "Marked as taking emergencies")
        kind, name, details = extracts.vet({"name": "Paws", "opening_hours": "Mo-Fr 09:00-17:00"})
        self.assertEqual((kind, name), (1, "Paws"))
        self.assertNotIn("Emergencies", rows(details))

        kind, name, details = extracts.pharmacy(
            {"brand": "Boots", "opening_hours": "24 / 7", "dispensing": "yes", "website": "https://example.org"}
        )
        self.assertEqual((kind, name), (0, "Boots"))
        self.assertEqual(rows(details), {"Dispenses prescriptions": "Yes", "Opening hours": "24 / 7"})
        self.assertEqual(extracts.pharmacy({})[:2], (1, "Pharmacy"))

    def test_a_defibrillator_says_where_it_is_and_who_may_use_it(self):
        kind, name, details = extracts.defibrillator(
            {"access": "yes", "indoor": "no", "defibrillator:location": "On the wall by the door"}
        )
        self.assertEqual((kind, name), (0, "Defibrillator"))
        self.assertEqual(
            rows(details),
            {"Where": "On the wall by the door", "Indoors": "No", "Who may use it": "Anyone"},
        )
        self.assertEqual(extracts.defibrillator({})[0], 1)
        self.assertEqual(extracts.defibrillator({"access": "customers"})[0], 2)

    def test_an_address_is_as_much_as_is_recorded(self):
        self.assertEqual(extracts.address({}), "")
        self.assertEqual(extracts.address({"addr:city": "Lyon"}), "Lyon")
        self.assertEqual(extracts.address({"addr:full": "Km 4, Airport Road", "addr:town": "Juba"}), "Km 4, Airport Road, Juba")


class Answers(unittest.TestCase):
    def test_an_answer_cut_short_is_never_taken_for_the_whole(self):
        whole = {"elements": [{"type": "node", "id": 1, "lat": 1.0, "lon": 2.0}]}
        self.assertEqual(extracts.whole_answer(whole), whole["elements"])
        # A service that ran out of time still sends what it had found.
        partial = dict(whole, remark='runtime error: Query timed out in "print" at line 1 after 301 seconds.')
        with self.assertRaises(extracts.CutShort):
            extracts.whole_answer(partial)
        with self.assertRaises(extracts.CutShort):
            extracts.whole_answer({"elements": [], "remark": "runtime error: out of memory"})

    def test_an_answer_that_breaks_off_part_way_is_asked_for_again(self):
        # What happened to vets on 2026-12-04: the connection dropped 18 MB into the answer.
        class Answer:
            def __init__(self, broken):
                self.broken = broken

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            def read(self, *_):
                if self.broken:
                    raise http.client.IncompleteRead(b'{"elements": [')
                return b'{"elements": [{"type": "node", "id": 7}]}'

        asked = []

        def open_it(request, timeout=None):
            asked.append(request.full_url)
            return Answer(broken=len(asked) == 1)

        real, extracts.urllib.request.urlopen = extracts.urllib.request.urlopen, open_it
        try:
            with contextlib.redirect_stdout(io.StringIO()) as said:
                found = extracts.query('nwr["amenity"="veterinary"];')
        finally:
            extracts.urllib.request.urlopen = real
        self.assertEqual(found, [{"type": "node", "id": 7}])
        self.assertEqual(asked, list(extracts.ENDPOINTS[:2]))
        self.assertIn("did not answer", said.getvalue())

    def test_a_large_extract_is_asked_for_in_bands_that_cover_the_world_once(self):
        whole = extracts.query_text('nwr["amenity"="pharmacy"];')
        self.assertNotIn("bbox", whole)
        self.assertTrue(whole.endswith('(nwr["amenity"="pharmacy"];);out center tags qt;'))
        banded = extracts.query_text('nwr["amenity"="pharmacy"];', band=(5, 15))
        self.assertIn("[bbox:-90,5,90,15];", banded)
        # Each band starts where the one before it ended, from one side of the map to the other.
        self.assertEqual(extracts.BANDS[0][0], -180)
        self.assertEqual(extracts.BANDS[-1][1], 180)
        for before, after in zip(extracts.BANDS, extracts.BANDS[1:]):
            self.assertEqual(before[1], after[0])
        # Only Extracts that exist are named as large, and none of them is a route.
        self.assertLessEqual(extracts.IN_BANDS, set(extracts.EXTRACTS))
        self.assertFalse(extracts.IN_BANDS & extracts.ROUTES)

    def test_places_come_from_every_band_in_turn(self):
        asked = []

        def answer(selection, with_lines=False, band=None):
            asked.append(band)
            return [{"type": "node", "id": len(asked)}]

        real, extracts.query = extracts.query, answer
        pause, extracts.PAUSE_SECONDS = extracts.PAUSE_SECONDS, 0
        try:
            found = list(extracts.places("pharmacies", "x"))
            self.assertEqual(asked, list(extracts.BANDS))
            self.assertEqual(len(found), len(extracts.BANDS))
            asked.clear()
            self.assertEqual(len(list(extracts.places("dams", "x"))), 1)
            self.assertEqual(asked, [None])
        finally:
            extracts.query, extracts.PAUSE_SECONDS = real, pause


if __name__ == "__main__":
    unittest.main()
