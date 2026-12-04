//! The Listings behind the Emergency Theme: places to turn to when something has gone
//! wrong, each an Extract the project builds from OpenStreetMap.

use crate::listing::Listing;
use crate::places::{extract, extract_url};

/// Hospitals, as mapped in OpenStreetMap.
pub const HOSPITALS: Listing = extract(extract_url!("hospitals.tsv"), "hospitals.tsv");
/// Classes of hospital, by what is recorded about taking emergencies.
pub mod hospital_class {
    pub const EMERGENCY_DEPARTMENT: u8 = 0;
    pub const NOT_RECORDED: u8 = 1;
    pub const NO_EMERGENCY_DEPARTMENT: u8 = 2;
}

/// Police stations, as mapped in OpenStreetMap.
pub const POLICE_STATIONS: Listing =
    extract(extract_url!("police_stations.tsv"), "police_stations.tsv");

/// Fire stations, as mapped in OpenStreetMap.
pub const FIRE_STATIONS: Listing = extract(extract_url!("fire_stations.tsv"), "fire_stations.tsv");

/// Where ambulances are kept, as mapped in OpenStreetMap.
pub const AMBULANCE_STATIONS: Listing = extract(
    extract_url!("ambulance_stations.tsv"),
    "ambulance_stations.tsv",
);

/// Embassies, consulates and other diplomatic posts, as mapped in OpenStreetMap.
pub const DIPLOMATIC_POSTS: Listing =
    extract(extract_url!("diplomatic_posts.tsv"), "diplomatic_posts.tsv");
/// Classes of diplomatic post.
pub mod post_class {
    pub const EMBASSY: u8 = 0;
    pub const CONSULATE: u8 = 1;
    pub const OTHER: u8 = 2;
}

/// Vets, as mapped in OpenStreetMap.
pub const VETS: Listing = extract(extract_url!("vets.tsv"), "vets.tsv");
/// Classes of vet, by whether one is marked as there for emergencies.
pub mod vet_class {
    pub const FOR_EMERGENCIES: u8 = 0;
    pub const OTHER: u8 = 1;
}

/// Pharmacies, as mapped in OpenStreetMap.
pub const PHARMACIES: Listing = extract(extract_url!("pharmacies.tsv"), "pharmacies.tsv");
/// Classes of pharmacy, by whether one is marked open at every hour.
pub mod pharmacy_class {
    pub const AROUND_THE_CLOCK: u8 = 0;
    pub const OTHER: u8 = 1;
}

/// Defibrillators, as mapped in OpenStreetMap.
pub const DEFIBRILLATORS: Listing =
    extract(extract_url!("defibrillators.tsv"), "defibrillators.tsv");
/// Classes of defibrillator, by who may use it.
pub mod defibrillator_class {
    pub const ANYONE: u8 = 0;
    pub const NOT_RECORDED: u8 = 1;
    pub const RESTRICTED: u8 = 2;
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_emergency_listing_is_an_extract_from_openstreetmap_with_a_file_of_its_own() {
        let listings = [
            HOSPITALS,
            POLICE_STATIONS,
            FIRE_STATIONS,
            AMBULANCE_STATIONS,
            DIPLOMATIC_POSTS,
            VETS,
            PHARMACIES,
            DEFIBRILLATORS,
        ];
        let mut files: Vec<&str> = listings.iter().map(|listing| listing.cache_name).collect();
        for listing in &listings {
            assert_eq!(listing.source, "OpenStreetMap");
            assert!(
                listing.url.ends_with(&format!(
                    "/releases/download/extracts/{}",
                    listing.cache_name
                )),
                "{}",
                listing.url
            );
        }
        files.sort_unstable();
        files.dedup();
        assert_eq!(files.len(), listings.len());
    }
}
