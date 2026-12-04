//! Layers of Emergency Services: fixed places to turn to when something has gone
//! wrong, as OpenStreetMap's volunteers have mapped them.
//!
//! Each Layer keeps to its own colour, and within one the places most use in an
//! emergency are the brightest.

use orion_core::layer::{Theme, TimeCoverage};
use orion_data::emergency::{self, hospital_class, pharmacy_class, vet_class};

use crate::feature_layer::{Class, Show, Spec};

/// The credit OpenStreetMap's licence asks to be shown wherever its data is.
const OPENSTREETMAP: &str = "© OpenStreetMap contributors";

pub static HOSPITALS: Spec = Spec {
    name: "Hospitals",
    theme: Theme::Emergency,
    listing: emergency::HOSPITALS,
    classes: &[
        Class::new("With an emergency department", [255, 82, 82]),
        Class::new("Emergency department not recorded", [255, 171, 145]),
        Class::hidden("No emergency department", [176, 140, 140]),
    ],
    coverage: TimeCoverage::AnyMoment,
    show: Show::Always,
    dot_scale: |hospital| match hospital.class {
        hospital_class::EMERGENCY_DEPARTMENT => 1.4,
        _ => 1.0,
    },
    note: "As mapped by OpenStreetMap's volunteers. Hospitals nobody has mapped are \
           missing, and only about one in eight records whether it has an emergency \
           department, so \"not recorded\" does not mean it has none. In an emergency, \
           ring the local emergency number.",
    attribution: OPENSTREETMAP,
    cluster: true,
    routes: false,
    ring_km: 0.0,
};

pub static POLICE_STATIONS: Spec = Spec {
    name: "Police stations",
    theme: Theme::Emergency,
    listing: emergency::POLICE_STATIONS,
    classes: &[Class::new("Police stations", [83, 109, 254])],
    coverage: TimeCoverage::AnyMoment,
    show: Show::Always,
    dot_scale: |_| 1.0,
    note: "As mapped by OpenStreetMap's volunteers. Stations nobody has mapped are \
           missing, and one that is mapped may not be staffed or open to the public at \
           every hour. In an emergency, ring the local emergency number.",
    attribution: OPENSTREETMAP,
    cluster: true,
    routes: false,
    ring_km: 0.0,
};

pub static FIRE_STATIONS: Spec = Spec {
    name: "Fire stations",
    theme: Theme::Emergency,
    listing: emergency::FIRE_STATIONS,
    classes: &[Class::new("Fire stations", [255, 145, 0])],
    coverage: TimeCoverage::AnyMoment,
    show: Show::Always,
    dot_scale: |_| 1.0,
    note: "As mapped by OpenStreetMap's volunteers. Stations nobody has mapped are \
           missing. Many are crewed by volunteers and stand empty until they are \
           called out. In an emergency, ring the local emergency number.",
    attribution: OPENSTREETMAP,
    cluster: true,
    routes: false,
    ring_km: 0.0,
};

pub static AMBULANCE_STATIONS: Spec = Spec {
    name: "Ambulance stations",
    theme: Theme::Emergency,
    listing: emergency::AMBULANCE_STATIONS,
    classes: &[Class::new("Ambulance stations", [255, 64, 129])],
    coverage: TimeCoverage::AnyMoment,
    show: Show::Always,
    dot_scale: |_| 1.0,
    note: "Where ambulances are kept, as mapped by OpenStreetMap's volunteers: not \
           somewhere to walk in for treatment. Few countries have theirs mapped. In an \
           emergency, ring the local emergency number.",
    attribution: OPENSTREETMAP,
    cluster: true,
    routes: false,
    ring_km: 0.0,
};

pub static DIPLOMATIC_POSTS: Spec = Spec {
    name: "Embassies and consulates",
    theme: Theme::Emergency,
    listing: emergency::DIPLOMATIC_POSTS,
    classes: &[
        Class::new("Embassies", [206, 147, 216]),
        Class::new("Consulates", [149, 117, 205]),
        Class::new("Other diplomatic posts", [121, 134, 203]),
    ],
    coverage: TimeCoverage::AnyMoment,
    show: Show::Always,
    dot_scale: |_| 1.2,
    note: "As mapped by OpenStreetMap's volunteers. Search for a country's name to find \
           its posts. Posts move, and an honorary consul keeps short hours, so ring \
           ahead before travelling to one.",
    attribution: OPENSTREETMAP,
    cluster: true,
    routes: false,
    ring_km: 0.0,
};

pub static VETS: Spec = Spec {
    name: "Vets",
    theme: Theme::Emergency,
    listing: emergency::VETS,
    classes: &[
        Class::new("Marked as there for emergencies", [0, 230, 118]),
        Class::new("Other vets", [129, 199, 132]),
    ],
    coverage: TimeCoverage::AnyMoment,
    show: Show::Always,
    dot_scale: |vet| match vet.class {
        vet_class::FOR_EMERGENCIES => 1.4,
        _ => 1.0,
    },
    note: "As mapped by OpenStreetMap's volunteers, who seldom record which vets take \
           emergencies. The ones that stand out are marked as open around the clock or \
           as taking them; others may too. Ring ahead.",
    attribution: OPENSTREETMAP,
    cluster: true,
    routes: false,
    ring_km: 0.0,
};

pub static PHARMACIES: Spec = Spec {
    name: "Pharmacies",
    theme: Theme::Emergency,
    listing: emergency::PHARMACIES,
    classes: &[
        Class::new("Marked as open around the clock", [0, 229, 255]),
        Class::new("Other pharmacies", [128, 203, 196]),
    ],
    coverage: TimeCoverage::AnyMoment,
    show: Show::Always,
    dot_scale: |pharmacy| match pharmacy.class {
        pharmacy_class::AROUND_THE_CLOCK => 1.3,
        _ => 1.0,
    },
    note: "As mapped by OpenStreetMap's volunteers. Pharmacies nobody has mapped are \
           missing, and opening hours go stale, so ring ahead. Many countries name a \
           pharmacy to stay open each night in turn, which is not shown here.",
    attribution: OPENSTREETMAP,
    cluster: true,
    routes: false,
    ring_km: 0.0,
};

pub static DEFIBRILLATORS: Spec = Spec {
    name: "Defibrillators",
    theme: Theme::Emergency,
    listing: emergency::DEFIBRILLATORS,
    classes: &[
        Class::new("For anyone to use", [255, 234, 0]),
        Class::new("Not recorded who may use it", [255, 245, 157]),
        Class::hidden("Not open to everyone", [189, 183, 107]),
    ],
    coverage: TimeCoverage::AnyMoment,
    show: Show::Always,
    dot_scale: |_| 1.0,
    note: "As mapped by OpenStreetMap's volunteers. One that is mapped may have been \
           moved, or be inside a building that is shut. Ring the emergency number \
           first: the person who answers knows where the nearest working one is.",
    attribution: OPENSTREETMAP,
    cluster: true,
    routes: false,
    ring_km: 0.0,
};

/// Every Layer in this module, in the order they are listed.
pub static ALL: [&Spec; 8] = [
    &HOSPITALS,
    &POLICE_STATIONS,
    &FIRE_STATIONS,
    &AMBULANCE_STATIONS,
    &DIPLOMATIC_POSTS,
    &VETS,
    &PHARMACIES,
    &DEFIBRILLATORS,
];

#[cfg(test)]
mod tests {
    use orion_data::emergency::{defibrillator_class, post_class};

    use super::*;

    #[test]
    fn emergency_is_its_own_theme_with_hospitals_first() {
        let names: Vec<&str> = ALL.iter().map(|spec| spec.name).collect();
        assert_eq!(
            names,
            [
                "Hospitals",
                "Police stations",
                "Fire stations",
                "Ambulance stations",
                "Embassies and consulates",
                "Vets",
                "Pharmacies",
                "Defibrillators"
            ]
        );
        for spec in ALL {
            assert_eq!(spec.theme, Theme::Emergency, "{}", spec.name);
            assert_eq!(spec.listing.source, "OpenStreetMap", "{}", spec.name);
            // OpenStreetMap's licence asks for the credit, and these are places that
            // stay put, by the hundred thousand.
            assert_eq!(spec.attribution, OPENSTREETMAP, "{}", spec.name);
            assert!(spec.cluster, "{}", spec.name);
            assert!(
                spec.note.contains("OpenStreetMap's volunteers"),
                "{}",
                spec.name
            );
        }
    }

    #[test]
    fn each_layer_has_a_class_for_every_kind_its_extract_carries() {
        assert_eq!(
            HOSPITALS.classes.len(),
            usize::from(hospital_class::NO_EMERGENCY_DEPARTMENT) + 1
        );
        assert_eq!(
            DIPLOMATIC_POSTS.classes.len(),
            usize::from(post_class::OTHER) + 1
        );
        assert_eq!(VETS.classes.len(), usize::from(vet_class::OTHER) + 1);
        assert_eq!(
            PHARMACIES.classes.len(),
            usize::from(pharmacy_class::OTHER) + 1
        );
        assert_eq!(
            DEFIBRILLATORS.classes.len(),
            usize::from(defibrillator_class::RESTRICTED) + 1
        );
    }

    #[test]
    fn a_hospital_is_never_said_to_have_no_emergency_department_for_want_of_a_record() {
        let shown = |spec: &Spec, class: u8| spec.classes[usize::from(class)].on;
        assert!(shown(&HOSPITALS, hospital_class::NOT_RECORDED));
        assert!(
            HOSPITALS.classes[usize::from(hospital_class::NOT_RECORDED)]
                .label
                .contains("not recorded")
        );
        // What is known to be of no use in an emergency waits to be asked for.
        assert!(!shown(&HOSPITALS, hospital_class::NO_EMERGENCY_DEPARTMENT));
        assert!(!shown(&DEFIBRILLATORS, defibrillator_class::RESTRICTED));
        assert!(shown(&DEFIBRILLATORS, defibrillator_class::NOT_RECORDED));
        // The Layer is not called "Emergency vets": that is seldom recorded.
        assert_eq!(VETS.name, "Vets");
        assert!(shown(&VETS, vet_class::OTHER));
    }
}
