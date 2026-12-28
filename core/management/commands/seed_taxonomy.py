"""Seed the space-industry taxonomy — value-chain v2 + supporting facets.

Two sources:
  FACETS       — legacy per-facet node lists still in use (orbit_regime,
                 funding_type for event classification).
  TAXONOMY_V2  — the improved taxonomies (verbatim text, parsed at seed time):
                 value_chain, organisation_type, space_dependence, application,
                 end_market, customer_type, maturity, funding_stage, and the
                 research_area field tree used to classify PERSONS and
                 UNIVERSITIES (what they work on — science, engineering, law,
                 policy). `activity_status` is deliberately NOT a facet — it is
                 a per-value_chain-tag enum encoded in the classifier prompt
                 and stored on Classification.activity_status.

--deprecate-missing: marks nodes absent from TAXONOMY_V2 as deprecated
(never deletes — old Classification rows keep their FK) and retires the
superseded `technology` and `adjacent_sector` facets entirely.
"""
from django.core.management.base import BaseCommand
from core.models import Taxonomy, TaxonomyNode

# ── Legacy facets still seeded from structured lists ────────────────────────
# Format: (path, label, definition, examples)
FACETS = {
    'orbit_regime': {
        'label': 'Orbit Regime',
        'nodes': [
            ('vleo', 'VLEO (<400 km)', 'Very Low Earth Orbit — below 400 km altitude. Requires frequent orbital maintenance.', []),
            ('leo', 'LEO (400–2,000 km)', 'Low Earth Orbit — the most common regime for imaging, broadband constellations, ISS.', ['Starlink', 'Planet Labs']),
            ('meo', 'MEO (2,000–35,786 km)', 'Medium Earth Orbit — GNSS constellations (GPS, Galileo, Beidou) and some broadband.', ['O3b mPOWER']),
            ('geo', 'GEO (35,786 km)', 'Geostationary orbit — appears fixed above one point. Traditional broadcast and broadband.', ['Intelsat', 'SES']),
            ('heo', 'HEO (highly elliptical)', 'Highly Elliptical Orbit — used for Arctic coverage and some observation missions.', ['Molniya']),
            ('cislunar', 'Cislunar', 'The region between Earth and the Moon including Lunar orbit. Artemis-era programmes.', ['NASA Artemis', 'Astrobotic']),
            ('interplanetary', 'Interplanetary', 'Missions beyond cislunar space: Mars, asteroids, outer planets.', ['SpaceX Starship', 'Rocket Lab CAPSTONE']),
        ],
    },
    'funding_type': {
        'label': 'Funding Type',
        'nodes': [
            ('equity', 'Equity Investment', 'Any investment in exchange for an ownership stake in the company.', []),
            ('equity.pre_seed', 'Pre-Seed / Friends & Family', 'Very early capital from founders, friends, family, or angels before a formal seed round.', []),
            ('equity.seed', 'Seed Round', 'First institutional equity round, typically from angel groups or early-stage VCs.', []),
            ('equity.series_a', 'Series A', 'First significant venture capital round, typically $2M–$20M.', []),
            ('equity.series_b', 'Series B', 'Scale-up round following product-market fit, typically $15M–$100M.', []),
            ('equity.series_c', 'Series C', 'Growth round for established startups expanding into new markets.', []),
            ('equity.series_d_plus', 'Series D+', 'Late-stage venture rounds (D, E, F…) for companies approaching IPO or at scale.', []),
            ('equity.growth', 'Growth Equity', 'Minority equity investment in mature, profitable or near-profitable companies.', []),
            ('equity.strategic', 'Strategic / Corporate VC', 'Investment from a corporate venture arm or strategic investor (not a traditional VC).', ['Airbus Ventures', 'In-Q-Tel', 'Boeing HorizonX']),
            ('equity.secondary', 'Secondary Sale', 'Purchase of existing shares from early investors or employees, not new capital to the company.', []),
            ('equity.ipo', 'IPO', 'Initial public offering — company lists shares on a stock exchange for the first time.', ['Virgin Galactic', 'Rocket Lab']),
            ('equity.spac', 'SPAC Merger', 'Company goes public via merger with a Special Purpose Acquisition Company.', ['Astra', 'Momentus']),
            ('equity.crowdfunding', 'Equity Crowdfunding', 'Equity investment raised from the public via regulated crowdfunding platforms.', ['Seedrs', 'Republic', 'Crowdcube']),
            ('grant', 'Grant / Non-Dilutive Public Funding', 'Public funding awarded without equity dilution.', []),
            ('grant.horizon_europe', 'Horizon Europe', 'EU Framework Programme for Research and Innovation (2021–2027). Calls under Cluster 4 (Space) and others.', ['ESA', 'European Commission']),
            ('grant.esa_programme', 'ESA Programme Funding', 'Funding from ESA programmes: GSTP, ARTES, ScyLight, NAVISP, FAST, BIC, etc.', ['ESA']),
            ('grant.national_agency', 'National Space Agency Grant', 'Grants from national space agencies: UKSA, CNES, DLR, ASI, JAXA, ISRO, KARI, etc.', []),
            ('grant.sbir_sttr', 'SBIR / STTR (US)', 'US Small Business Innovation Research and Technology Transfer programmes from NASA, DoD, NSF.', ['NASA', 'DoD']),
            ('grant.government', 'Government / Ministry Grant', 'Direct grants from ministries, innovation agencies (Innovate UK, Bpifrance, CDTI, etc.).', ['Innovate UK', 'Bpifrance', 'CDTI']),
            ('grant.prize', 'Competition Prize / Award', 'Cash prize won in a technology competition (XPRIZE, ESA BIC prize, etc.).', ['XPRIZE']),
            ('grant.innovation_voucher', 'Innovation Voucher', 'Small non-dilutive voucher for accessing research infrastructure or expertise.', []),
            ('non_equity', 'Non-Equity / Non-Dilutive Capital', 'Capital that is neither a grant nor traditional equity.', []),
            ('non_equity.revenue_based', 'Revenue-Based Financing', 'Capital repaid as a percentage of future revenues, no equity dilution.', []),
            ('non_equity.in_kind', 'In-Kind / Incubation Support', 'Non-cash support: lab access, ESA BIC incubation, co-working, computing credits.', ['ESA BIC']),
            ('non_equity.contract_rd', 'Funded R&D Contract', 'Customer pays company to develop a technology; company retains IP or shares it.', ['ESA', 'DARPA', 'NASA']),
            ('debt', 'Debt Financing', 'Capital borrowed and repaid with interest, no equity dilution.', []),
            ('debt.venture_debt', 'Venture Debt', 'Debt extended to venture-backed startups, often alongside an equity round.', ['Kreos Capital', 'Silicon Valley Bank']),
            ('debt.bank_loan', 'Bank Loan / Credit Facility', 'Traditional commercial bank lending or revolving credit facility.', []),
            ('debt.bond', 'Corporate Bond', 'Debt security issued to investors in public or private markets.', []),
            ('debt.eib_eif', 'EIB / EIF Loan or Guarantee', 'Financing from the European Investment Bank or European Investment Fund.', ['EIB', 'EIF']),
            ('debt.government_loan', 'Government-Backed Loan', 'Loan guaranteed or subsidised by a government or development bank.', []),
            ('convertible', 'Convertible Instrument', 'Debt or right that converts into equity at a future round or event.', []),
            ('convertible.safe', 'SAFE Note', 'Simple Agreement for Future Equity — converts at a priced round, no maturity date.', []),
            ('convertible.note', 'Convertible Note', 'Interest-bearing debt that converts to equity at a future round, with maturity date.', []),
            ('convertible.bond', 'Convertible Bond', 'Bond that can be converted to equity at a set price, typically issued by larger companies.', []),
        ],
    },
}

# ── Value-chain taxonomy v2 (verbatim source text, parsed at seed time) ─────
# Format per line: "  path: Label — Definition" (em-dash separator).
TAXONOMY_V2 = {
    'value_chain': """
  upstream: Upstream — Design and manufacture of space and ground hardware, before it is launched or put into service.
  upstream.launch_vehicle_manufacturing: Launch Vehicle Manufacturing — Design and manufacture of launch vehicles, stages and boosters. Selling launches belongs in launch.
  upstream.launch_vehicle_manufacturing.complete_vehicles: Complete Launch Vehicles — Prime designers and builders of whole launch vehicles.
  upstream.launch_vehicle_manufacturing.structures_stages: Stages, Tanks & Structures — Suppliers of stages, tanks, fairings and other launch vehicle structures.
  upstream.propulsion: Propulsion Systems — Engines, motors and thrusters for launch vehicles and spacecraft.
  upstream.propulsion.chemical: Chemical Propulsion — Liquid, solid, hybrid, monopropellant and cold-gas systems.
  upstream.propulsion.electric: Electric Propulsion — Hall-effect, gridded ion, electrospray and other electrically powered thrusters.
  upstream.propulsion.advanced: Advanced Propulsion — Nuclear, solar sail, beamed-energy and other emerging propulsion concepts.
  upstream.satellite_manufacturing: Satellite Manufacturing — Design and manufacture of complete satellites and satellite buses.
  upstream.satellite_manufacturing.nanosatellites: Nanosatellites & Smaller (up to 10 kg) — Satellites up to 10 kg, including most small CubeSats.
  upstream.satellite_manufacturing.microsatellites: Microsatellites (over 10 to 100 kg) — Satellites over 10 kg and up to 100 kg, including larger CubeSats.
  upstream.satellite_manufacturing.minisatellites: Minisatellites (over 100 to 500 kg) — Satellites over 100 kg and up to 500 kg.
  upstream.satellite_manufacturing.large_satellites: Large Satellites (over 500 kg) — Satellites over 500 kg in any orbit.
  upstream.payloads_instruments: Payloads & Instruments — Cameras, radar, radio-frequency, communications, navigation and scientific payloads.
  upstream.payloads_instruments.optical: Optical Payloads — Visible, infrared, multispectral and hyperspectral cameras and telescopes.
  upstream.payloads_instruments.radar: Radar Payloads — Synthetic aperture radar, altimeters and other active microwave instruments.
  upstream.payloads_instruments.communications: Communications Payloads — Transponders, processors and antennas that provide a satellite's communications service.
  upstream.payloads_instruments.navigation: Navigation Payloads — Atomic clocks, signal generators and other satellite navigation payloads.
  upstream.payloads_instruments.science_sensing: Scientific & Other Sensing Payloads — Spectrometers, particle detectors, atmospheric sounders and radio-frequency sensors.
  upstream.components_subsystems: Components & Subsystems — Parts and subsystems supplied to spacecraft and launch vehicle builders.
  upstream.components_subsystems.avionics_electronics: Avionics & Electronics — Onboard computers, radiation-tolerant chips, data handling and flight software.
  upstream.components_subsystems.power: Power Systems — Solar arrays, batteries, power management and space nuclear power sources.
  upstream.components_subsystems.guidance_control: Guidance, Navigation & Control — Star trackers, reaction wheels, gyroscopes and other attitude and orbit control equipment.
  upstream.components_subsystems.communications: Communications Subsystems — Onboard radios, antennas and optical inter-satellite link terminals.
  upstream.components_subsystems.structures_thermal: Structures, Mechanisms & Thermal — Structures, deployables, separation systems and thermal control.
  upstream.components_subsystems.robotics: Space Robotics — Robotic arms, grippers, docking equipment and autonomous manipulation systems.
  upstream.components_subsystems.materials: Materials & Additive Manufacturing — Composites, alloys, coatings and printed parts for space hardware.
  upstream.components_subsystems.quantum_security: Quantum & Secure Hardware — Quantum communication equipment, encryption units and secure onboard hardware.
  upstream.crewed_spacecraft: Crewed Spacecraft & Spaceplanes — Design and manufacture of human-rated vehicles, spacesuits and life-support systems.
  upstream.crewed_spacecraft.vehicles: Crew Vehicles — Capsules, spaceplanes and crewed landers.
  upstream.crewed_spacecraft.life_support_suits: Life Support & Spacesuits — Environmental control, spacesuits, crew health and space food systems.
  upstream.ground_segment_hardware: Ground Segment Hardware — Ground station antennas, modems, tracking and control equipment.
  upstream.ground_segment_hardware.antennas_rf: Ground Antennas & RF Equipment — Dishes, phased arrays, amplifiers, modems and radio-frequency equipment.
  upstream.ground_segment_hardware.optical_ground: Optical Ground Stations — Telescopes and terminals for laser communications with satellites.
  upstream.ground_segment_hardware.support_equipment: Ground Support Equipment — Fuelling, handling, checkout and transport equipment for spacecraft and launchers.
  upstream.user_terminals: Satellite User Terminals & Chipsets — Terminals, antennas, modems and chipsets used by satellite communications customers.
  upstream.pnt_equipment: GNSS & PNT Equipment — GNSS receivers, chipsets, antennas, timing devices and resilient positioning hardware. Satellite navigation payloads belong in payloads_instruments.
  upstream.astronomy_equipment: Astronomy Equipment — Ground-based telescopes, mirrors and instruments for observatories or amateur astronomers. Instruments flown in space belong in payloads_instruments.
  upstream.systems_integration: Space Systems Integration — Prime contracting that combines spacecraft, launch and ground elements into complete missions.
  upstream.test_services: Assembly & Test Services — Contract assembly, integration, environmental testing and qualification of space hardware.
  launch: Launch — Transport from Earth to space, and the sites and services that support it.
  launch.orbital: Orbital Launch Services — Sale and operation of launches to orbit or beyond.
  launch.orbital.small_lift: Small Lift (up to 2,000 kg to LEO) — Vehicles able to deliver up to 2,000 kg to LEO.
  launch.orbital.medium_lift: Medium Lift (over 2,000 to 20,000 kg to LEO) — Vehicles able to deliver over 2,000 kg and up to 20,000 kg to LEO.
  launch.orbital.heavy_lift: Heavy Lift (over 20,000 to 50,000 kg to LEO) — Vehicles able to deliver over 20,000 kg and up to 50,000 kg to LEO.
  launch.orbital.super_heavy_lift: Super Heavy Lift (over 50,000 kg to LEO) — Vehicles able to deliver more than 50,000 kg to LEO.
  launch.suborbital: Suborbital Launch Services — Sounding rockets and other uncrewed suborbital flights for research and testing.
  launch.rideshare_brokerage: Rideshare & Launch Brokerage — Launch procurement, payload aggregation, integration and deployment services.
  launch.spaceports_ranges: Spaceports, Ranges & Test Sites — Launch sites, ranges, engine test sites, tracking and recovery support.
  launch.spaceports_ranges.spaceports: Spaceports & Launch Sites — Owners and operators of vertical, horizontal or sea-based launch sites.
  launch.spaceports_ranges.ranges_recovery: Ranges, Tracking & Recovery — Range safety, flight tracking, landing sites and recovery services.
  launch.spaceports_ranges.test_sites: Engine & Vehicle Test Sites — Facilities for engine firings, stage tests and flight-test campaigns.
  in_space: In-Space Economy — Systems and services whose main activity takes place in orbit, in deep space or on other celestial bodies. Covers both building and operating them.
  in_space.transportation: In-Space Transportation — Orbital transfer vehicles, space tugs and last-mile satellite delivery.
  in_space.servicing: In-Orbit Servicing — Inspection, refuelling, repair, relocation, assembly and life extension.
  in_space.debris_removal: Debris Removal & End-of-Life — Active debris removal and satellite disposal services.
  in_space.stations_habitats: Space Stations & Habitats — Crewed or crew-tended stations, modules and habitats.
  in_space.stations_habitats.stations: Orbital Stations — Developers and operators of complete stations or station modules.
  in_space.stations_habitats.station_services: Station Services — Research facilities, cargo, airlocks and payload services aboard stations.
  in_space.human_spaceflight: Human Spaceflight & Tourism — Crewed orbital or suborbital flights, astronaut missions and training.
  in_space.human_spaceflight.orbital: Orbital Human Spaceflight — Crewed missions to orbit or beyond.
  in_space.human_spaceflight.suborbital: Suborbital Human Spaceflight — Crewed suborbital flights, including those for tourism and research.
  in_space.human_spaceflight.near_space: Near-Space & Weightless Experiences — Passenger balloon flights to the stratosphere and parabolic flights, below the boundary of space.
  in_space.human_spaceflight.training: Astronaut Training & Mission Support — Crew selection, training, medical support and private mission arrangement.
  in_space.manufacturing_research: In-Space Manufacturing & Microgravity — Production, research and sample-return services using the space environment.
  in_space.manufacturing_research.production: In-Space Production — Manufacture of materials, medicines or components in orbit.
  in_space.manufacturing_research.microgravity_services: Microgravity Research Services — Access to microgravity experiments in orbit, on parabolic flights or in drop towers.
  in_space.manufacturing_research.reentry_return: Re-Entry & Return — Capsules and services that bring cargo or experiments back to Earth.
  in_space.lunar_planetary_systems: Lunar & Planetary Systems — Landers, rovers, surface infrastructure and delivery to the Moon and other bodies.
  in_space.lunar_planetary_systems.landers_transport: Landers & Delivery — Landers and payload delivery to the Moon or other bodies.
  in_space.lunar_planetary_systems.surface_mobility: Rovers & Surface Mobility — Rovers, hoppers and other surface vehicles.
  in_space.lunar_planetary_systems.surface_infrastructure: Surface Infrastructure — Power, habitats, construction, communications and navigation for planetary surfaces.
  in_space.resources: Space Resources — Prospecting, extraction and use of lunar, asteroid or planetary materials.
  in_space.orbital_infrastructure: Orbital Computing & Energy — Orbital data centres, edge computing services and space-based solar power.
  in_space.orbital_infrastructure.computing: Orbital Computing & Storage — Data centres, cloud and edge computing in orbit.
  in_space.orbital_infrastructure.energy: Space-Based Energy — Space-based solar power, power beaming and orbital power services.
  in_space.orbital_infrastructure.data_relay: Data Relay Networks — Relay services between spacecraft and the ground.
  in_space.hosted_demonstration: Hosted Payloads & In-Orbit Demonstration — Flight opportunities that host or validate customers' technology in orbit.
  in_space.memorial_entertainment: Memorial, Art & Entertainment Payloads — Memorial flights, artworks, advertising and entertainment content flown in or produced from space.
  operations: Operations & Ground Services — Operation of satellites, and the networks and services that keep them working safely.
  operations.satellite_operators: Satellite Operators — Organisations that own or control satellites used to deliver a service.
  operations.satellite_operators.communications: Communications Satellite Operators — Operators of communications satellites in any orbit.
  operations.satellite_operators.earth_observation: Earth Observation Satellite Operators — Operators of optical, radar, weather, radio-frequency or other sensing satellites.
  operations.satellite_operators.navigation: Navigation Satellite Operators — Operators of global, regional or commercial navigation satellites and augmentation systems.
  operations.satellite_operators.science_exploration: Science & Exploration Mission Operators — Operators of space telescopes, planetary probes and other science missions.
  operations.fleet_management: Mission & Fleet Operations — Mission control, flight dynamics and constellation management provided to third parties. Operators running their own satellites use satellite_operators.
  operations.ground_station_services: Ground Station Services — Ground station networks, telemetry and command, data downlink and ground-station-as-a-service.
  operations.ground_station_services.networks: Ground Station Networks — Owners and operators of ground stations and teleports.
  operations.ground_station_services.virtual_platforms: Ground Service Platforms — Software or aggregators that schedule and virtualise ground station access.
  operations.space_situational_awareness: Space Situational Awareness & Traffic Management — Object tracking, collision avoidance and space traffic coordination, whether civil or commercial. Military command and space control belong in defence_space_operations.
  operations.space_situational_awareness.tracking_data: Tracking Sensors & Data — Radar, optical or space-based tracking and object catalogues.
  operations.space_situational_awareness.traffic_services: Collision Avoidance & Traffic Services — Conjunction alerts, manoeuvre planning and traffic coordination.
  operations.space_weather: Space Weather Services — Monitoring and forecasting of solar and geomagnetic conditions.
  operations.defence_space_operations: Defence Space Operations — Military and intelligence bodies that command space forces or operate military satellites, missile warning or space control. Their suppliers use other nodes with end_market set to defence_security.
  operations.high_altitude_platforms: High-Altitude Platforms — Stratospheric aircraft, airships and balloons that provide satellite-like communications or sensing. Borderline scope; crewed balloon tourism belongs in in_space.human_spaceflight.near_space.
  downstream: Downstream — Services, data products and applications delivered to users on Earth.
  downstream.connectivity: Satellite Connectivity Services — Sale of satellite communications capacity or services, including resale and managed services.
  downstream.connectivity.broadband: Satellite Broadband — Fixed internet access for homes, businesses, communities and remote sites.
  downstream.connectivity.mobility: Mobility Connectivity — Satellite internet for ships, aircraft and vehicles.
  downstream.connectivity.direct_to_device: Direct-to-Device — Services that connect satellites directly to standard mobile phones, including those based on 5G non-terrestrial network standards.
  downstream.connectivity.iot_m2m: Satellite IoT & M2M — Low-data-rate links for sensors, trackers and machines, including cellular IoT devices.
  downstream.connectivity.backhaul_network_integration: Backhaul & Network Integration — Satellite links integrated into terrestrial or 5G networks. Links direct to phones belong in direct_to_device.
  downstream.connectivity.secure_satcom: Secure & Sovereign Satcom — Protected or resilient satellite communications for government, defence and critical users.
  downstream.connectivity.broadcast_media: Broadcast & Media Distribution — Satellite television, radio and video distribution.
  downstream.geospatial: Geospatial Data & Analytics — Products and services based on satellite sensing data.
  downstream.geospatial.data_processing: Data Processing — Calibration, correction, fusion and conversion of raw satellite data into usable products.
  downstream.geospatial.data_platforms: Data Platforms & Distribution — Marketplaces, archives, tasking platforms and resale of satellite data.
  downstream.geospatial.analytics: Analytics & Applications — Insights, alerts and decision tools derived from satellite data, whether or not they use AI. Use end_market to show the sector served.
  downstream.pnt_services: Positioning, Navigation & Timing Services — Correction, timing, tracking and location services that depend on satellite navigation.
  downstream.pnt_services.augmentation_corrections: Augmentation & Corrections — Precise positioning, correction networks and integrity services.
  downstream.pnt_services.location_applications: Location & Tracking Applications — Fleet, asset, personal and machine-guidance applications.
  downstream.pnt_services.timing_resilience: Timing & Resilience Services — Precise timing, interference monitoring and alternatives to satellite navigation.
  downstream.end_users: End Users of Space Services — Organisations that use space data or services in their own non-space business and do not resell them.
  support_services: Support Services & Ecosystem — Services, funding, research and coordination that enable the space sector.
  support_services.software_engineering: Software & Engineering Services — Mission design, simulation, digital engineering, cybersecurity and specialist engineering support.
  support_services.software_engineering.mission_software: Mission Software — Software sold for spacecraft design, simulation, testing, mission planning and operations.
  support_services.software_engineering.cybersecurity: Space Cybersecurity — Protection of spacecraft, links and ground systems.
  support_services.software_engineering.engineering_services: Engineering Services — Contract engineering, technical assistance and specialist staffing.
  support_services.investment: Investment & Finance — Venture capital, private equity, funds, lenders and advisers financing space activity.
  support_services.investment.venture_growth: Venture & Growth Investors — Venture capital, corporate venture and growth equity.
  support_services.investment.public_funding: Public & Development Funding — Public investment banks, sovereign funds and grant programmes.
  support_services.investment.asset_managers_lenders: Asset Managers, Private Equity & Lenders — Listed funds, private equity, banks and debt providers.
  support_services.investment.advisory: Financial Advisory — Investment banking, valuation and transaction advice.
  support_services.insurance: Space Insurance — Underwriting and brokerage for launch, in-orbit and liability risks.
  support_services.legal_regulatory: Legal, Regulatory & Spectrum — Space law, licensing, export control, spectrum filing and compliance services.
  support_services.legal_regulatory.regulators: Regulators & Licensing Bodies — Authorities that license launches, satellites, spectrum or remote sensing.
  support_services.legal_regulatory.legal_compliance: Legal & Compliance Services — Law firms and advisers on licensing, export control and liability.
  support_services.legal_regulatory.spectrum: Spectrum & Orbital Filing Services — Frequency coordination, filings and interference advice.
  support_services.policy_governance: Policy & International Governance — Treaty bodies, think tanks and advocacy on space law, sustainability and security policy.
  support_services.consulting_intelligence: Consulting & Market Intelligence — Strategy advice, market research and industry data.
  support_services.programme_ecosystem: Programme & Ecosystem Development — Management of space programmes, clusters, accelerators, standards and industry coordination.
  support_services.programme_ecosystem.space_agencies: Space Agencies & Programme Offices — Bodies that fund, procure and manage civil space programmes.
  support_services.programme_ecosystem.clusters_accelerators: Clusters, Incubators & Accelerators — Regional clusters, incubators, accelerators and innovation hubs.
  support_services.programme_ecosystem.associations_standards: Associations & Standards Bodies — Trade associations, professional societies and standards groups.
  support_services.education_outreach: Education, Workforce & Media — Training, outreach, events and specialist media.
  support_services.education_outreach.education_training: Education & Training — Degree programmes, courses, student missions and workforce training.
  support_services.education_outreach.media_events: Media, Events & Outreach — Specialist news, conferences, museums and public engagement.
  support_services.research: Space Science & Research — Astronomy, planetary science, Earth science and applied space research.
  support_services.research.astronomical_observatories: Astronomical Observatories — Organisations that run telescopes or observatory facilities. Research without running a facility belongs in space_science.
  support_services.research.space_science: Space Science — Astronomy, astrophysics, heliophysics and planetary science.
  support_services.research.earth_science: Earth & Climate Science — Research on Earth systems using satellite data.
  support_services.research.technology_research: Space Technology Research — Applied research on propulsion, materials, communications and other space technology.
  support_services.research.life_sciences: Space Life Sciences — Space medicine, biology and human performance research.
  support_services.logistics: Space Logistics & Supply — Specialist transport, storage, propellants, parts distribution and procurement services.
""",
    'organisation_type': """
  company: Company — Privately or publicly owned commercial business.
  state_owned_enterprise: State-Owned Enterprise — Commercial organisation controlled by a government.
  government_agency: Civil Government Body — Space agency, ministry or other civil public body, excluding regulators.
  regulator: Regulator — Public authority whose main role is licensing or oversight.
  defence_body: Defence or Intelligence Body — Armed force, defence ministry, defence agency or intelligence organisation.
  joint_venture_consortium: Joint Venture or Consortium — Entity or formal grouping created by several organisations.
  intergovernmental: Intergovernmental Organisation — Body established or governed by several states.
  research_body: Research or Academic Body — University, laboratory, research institute or observatory.
  investor: Investor — Fund, venture firm, asset manager or other capital provider.
  association_nonprofit: Association or Non-Profit — Trade body, cluster, foundation, charity or standards group.
""",
    'space_dependence': """
  core: Core — Space is all or nearly all of the organisation's activity.
  major: Major — Space is a substantial division or product line within a wider organisation.
  minor: Minor — Space is a small part of a wider organisation.
  user_only: User Only — Buys and uses space services but does not supply them.
""",
    'application': """
  communications: Communications — Voice, data, broadcast and relay.
  earth_observation: Earth Observation — Imaging and sensing of the Earth's land, oceans and atmosphere.
  navigation: Positioning, Navigation & Timing — Location, navigation and precise timing.
  rf_sensing: Radio-Frequency Sensing — Detection and location of radio signals from space.
  space_safety: Space Safety & Sustainability — Tracking, collision avoidance, debris and space weather.
  science: Space Science — Astronomy, heliophysics, planetary science and fundamental research.
  exploration: Exploration — Missions to the Moon, Mars, asteroids and deep space.
  human_spaceflight: Human Spaceflight — Transport, accommodation and support of people in space.
  in_space_production: In-Space Production & Infrastructure — Manufacturing, computing, energy and resources in space.
  cross_application: Cross-Application — Products or services not tied to a particular mission type, such as launch or components.
""",
    'end_market': """
  space_industry: Space Industry — Sells mainly to other space organisations.
  defence_security: Defence & Security — Military, intelligence, border and national security users.
  public_administration: Civil Government — Public services, planning, regulation and civil infrastructure.
  emergency_humanitarian: Emergency & Humanitarian — Disaster response, search and rescue, relief and development.
  telecom: Telecommunications — Mobile, fixed-line and internet network operators.
  media_broadcast: Media & Broadcast — Television, radio, news and live events.
  maritime: Maritime & Fisheries — Shipping, ports, offshore vessels and fisheries.
  aviation: Aviation — Airlines, airports, business aviation, drones and air traffic management.
  land_transport_logistics: Land Transport & Logistics — Automotive, rail, freight, fleets and supply chains.
  agriculture_forestry: Agriculture & Forestry — Farming, crop monitoring, forestry and land management.
  energy_utilities: Energy & Utilities — Oil, gas, power, renewables, water and pipelines.
  mining_resources: Mining — Mineral exploration, mine operations and site monitoring.
  construction_infrastructure: Construction & Infrastructure — Building, surveying, real estate and asset monitoring.
  finance_insurance: Finance & Insurance — Banking, trading, insurance and risk modelling.
  environment_climate: Weather, Environment & Climate — Weather, emissions, conservation and climate services.
  technology_cloud: Technology & Cloud — Software, cloud, semiconductor and data-centre companies.
  life_sciences_materials: Life Sciences & Materials — Pharmaceutical, biotechnology and advanced materials users.
  research_education: Research & Education — Universities, laboratories and schools.
  consumer: Consumer & Leisure — Personal devices, home services, outdoor use and space tourism.
""",
    'customer_type': """
  commercial: Commercial — Private companies and enterprises.
  consumer: Consumer — Individuals buying for personal use.
  government: Government — Civil or military public bodies, including space agencies.
  institutional: Institutional — Universities, research institutes, non-profits and international bodies.
""",
    'maturity': """
  concept: Concept — Idea or design stage, with no working prototype.
  development: Development — Building or testing a prototype, with no operational product or service.
  early_operations: Early Operations — First product, service or mission in use, with limited customers or scale.
  operational: Operational — Established product, service or programme in regular use.
  inactive: Inactive — Closed, insolvent or no longer active in space.
""",
    'funding_stage': """
  pre_seed_seed: Pre-Seed or Seed — Earliest external funding.
  series_a: Series A — Latest completed round is Series A.
  series_b_plus: Series B or Later — Latest completed round is Series B or later, while still privately held.
  self_funded: Self-Funded — Funded by founders or revenue, with no known institutional equity round.
  private_owned: Private Equity or Privately Owned — Mature private company outside the venture funding cycle.
  public_listed: Publicly Listed — Shares traded on a stock exchange.
  subsidiary: Subsidiary — Majority-owned by another company.
  publicly_funded: Publicly Funded — Funded mainly by government or intergovernmental budgets.
  not_applicable: Not Applicable — Funding stage has no meaning for this organisation, such as an association or investor.
  undisclosed: Undisclosed — No reliable evidence available.
""",
    # ── research_area v2: the field tree for PERSONS and UNIVERSITIES ────────
    # One facet: what the person works ON (science, engineering, law, policy,
    # society) — never what they ARE (role labels live in job titles and the
    # employer link). Subject first, then technique (radar ice-scientist →
    # earth_science.cryosphere + remote_sensing.sar_radar).
    'research_area': """
  astronomy_astrophysics: Astronomy & Astrophysics — Study of the universe beyond the solar system.
  astronomy_astrophysics.cosmology: Cosmology — Origin, structure and evolution of the universe, including dark matter and dark energy.
  astronomy_astrophysics.galaxies: Galaxies & Interstellar Medium — Formation and evolution of galaxies, gas and dust, including the Milky Way.
  astronomy_astrophysics.stars: Stellar Astrophysics — Formation, structure and evolution of stars and stellar remnants.
  astronomy_astrophysics.exoplanets: Exoplanets — Detection and characterisation of planets around other stars.
  astronomy_astrophysics.high_energy: High-Energy & Multi-Messenger — Black holes, X-rays, gamma rays, cosmic rays, neutrinos and gravitational-wave sources.
  astronomy_astrophysics.instrumentation: Astronomical Instrumentation — Telescopes, detectors and techniques for observing on the ground or in space.
  heliophysics: Heliophysics & Space Plasmas — The Sun, the solar wind and their interaction with planets.
  heliophysics.solar_physics: Solar Physics — Solar interior, atmosphere, magnetic activity and eruptions.
  heliophysics.magnetospheres: Magnetospheres & Space Plasmas — Solar wind, radiation belts and plasma processes around planets.
  heliophysics.upper_atmosphere: Upper Atmosphere & Ionosphere — Thermosphere, ionosphere and reference atmospheres of Earth and planets.
  heliophysics.space_weather: Space Weather — Forecasting of solar and geomagnetic conditions and their effects on technology.
  planetary_science: Planetary Science — Origin, structure and processes of bodies in the solar system.
  planetary_science.lunar: Lunar Science — Geology, interior, volatiles and history of the Moon.
  planetary_science.mars: Mars Science — Geology, atmosphere, climate and past habitability of Mars.
  planetary_science.inner_planets: Mercury & Venus — Surfaces, interiors and atmospheres of Mercury and Venus.
  planetary_science.outer_planets: Outer Planets & Moons — Giant planets, rings and icy moons.
  planetary_science.small_bodies: Asteroids, Comets & Meteorites — Small bodies, dust and returned samples.
  planetary_science.planetary_defence: Planetary Defence — Detection, impact risk and deflection of near-Earth objects.
  astrobiology: Astrobiology & SETI — Origin and search for life beyond Earth.
  astrobiology.habitability_biosignatures: Habitability & Biosignatures — Habitable environments, extremophiles and signs of life.
  astrobiology.planetary_protection: Planetary Protection — Prevention of biological contamination between Earth and other bodies.
  astrobiology.seti: SETI — Search for signals or technology from intelligent life.
  fundamental_physics: Fundamental Physics in Space — Relativity, gravitation, quantum physics and precision clocks tested in or from space.
  earth_science: Earth System Science — Study of the Earth using satellite data. Choose by subject.
  earth_science.atmosphere_weather: Atmosphere & Weather — Weather, clouds, aerosols and atmospheric composition.
  earth_science.climate_carbon: Climate & Greenhouse Gases — Climate variability, carbon cycle and emissions.
  earth_science.oceans: Oceans & Coasts — Sea level, circulation, ocean colour and coastal change.
  earth_science.cryosphere: Cryosphere — Ice sheets, glaciers, sea ice and snow.
  earth_science.land_ecosystems: Land, Water & Ecosystems — Vegetation, agriculture, hydrology, biodiversity and land use.
  earth_science.solid_earth_geodesy: Solid Earth & Geodesy — Gravity, reference frames, ground deformation, earthquakes and volcanoes.
  earth_science.hazards_society: Hazards & Human Activity — Disasters, urban areas, health and humanitarian uses of satellite data.
  remote_sensing: Remote Sensing Methods — Sensors, algorithms and techniques for observing the Earth or planets. Choose by technique.
  remote_sensing.optical: Optical & Multispectral — Visible, near-infrared and multispectral imaging.
  remote_sensing.hyperspectral: Hyperspectral — Imaging spectroscopy in many narrow bands.
  remote_sensing.thermal_infrared: Thermal Infrared — Surface temperature and thermal emission sensing.
  remote_sensing.sar_radar: SAR, Radar & Altimetry — Active microwave sensing, including interferometry and radar altimetry.
  remote_sensing.passive_microwave: Passive Microwave — Microwave radiometry and sounding.
  remote_sensing.lidar: Lidar — Laser altimetry and atmospheric lidar.
  remote_sensing.gnss_remote_sensing: GNSS Remote Sensing — Reflectometry and radio occultation using navigation signals.
  remote_sensing.data_methods: Geospatial Data Methods — Calibration, data fusion, machine learning and processing of satellite data.
  life_sciences: Space Life Sciences — Biology, medicine and human performance in space.
  life_sciences.biology: Space Biology — Effects of space conditions on cells, microbes, plants and animals.
  life_sciences.biomedical: Space Medicine & Physiology — Health, bone and muscle loss, countermeasures and medical care in flight.
  life_sciences.radiation_health: Radiation Health — Biological effects of space radiation and protection of crews.
  life_sciences.human_factors: Human Factors & Behaviour — Psychology, ergonomics, team performance and habitability.
  life_sciences.life_support: Life Support & Space Food — Air, water, waste, food production, spacesuits and bioregenerative systems.
  microgravity_science: Microgravity Physical Sciences — Fluids, combustion, materials, crystals and soft matter in reduced gravity.
  propulsion: Propulsion Research — Engines and thrusters for launch vehicles and spacecraft.
  propulsion.chemical: Chemical Propulsion — Liquid, solid and hybrid rockets, combustion and propellants.
  propulsion.electric: Electric Propulsion — Hall-effect, gridded ion, electrospray and plasma thrusters.
  propulsion.nuclear: Nuclear Propulsion — Nuclear thermal, nuclear electric and fusion propulsion.
  propulsion.sails_beamed: Sails & Beamed Energy — Solar sails, tethers and laser or microwave-driven propulsion.
  propulsion.air_breathing: Air-Breathing & Combined Cycle — Scramjets, combined-cycle engines and atmosphere-breathing thrusters.
  aerothermodynamics: Aerodynamics, Re-Entry & Impact — Behaviour of vehicles and materials at high speed.
  aerothermodynamics.hypersonics_reentry: Hypersonics & Re-Entry — High-speed flow, heating, entry, descent and landing aerodynamics.
  aerothermodynamics.hypervelocity_impact: Hypervelocity Impact — Impact and penetration physics, including debris shielding tests.
  structures_materials: Structures & Materials — Spacecraft and launcher structures, mechanisms and materials.
  structures_materials.composites: Composite Structures — Carbon-fibre, metal-matrix and other composites.
  structures_materials.additive_manufacturing: Additive Manufacturing — 3D printing of space hardware on Earth.
  structures_materials.thermal_protection: Thermal Protection — Heat shields, ablatives and reusable protection materials.
  structures_materials.deployables_mechanisms: Deployables & Mechanisms — Deployable structures, tribology, joints and release systems.
  structures_materials.materials_environment: Materials in the Space Environment — Outgassing, atomic oxygen, radiation ageing and coatings.
  spacecraft_technology: Spacecraft Technology — Subsystems and enabling technology for spacecraft.
  spacecraft_technology.power_energy: Power & Energy — Solar cells, batteries, nuclear power sources and space-based solar power.
  spacecraft_technology.thermal_control: Thermal Control & Cryogenics — Heat pipes, radiators, coolers and cryogenic storage.
  spacecraft_technology.electronics_radiation: Electronics & Radiation Effects — Avionics, single-event effects and radiation-tolerant design.
  spacecraft_technology.computing_software: Onboard Computing & Software — Flight software, data handling and orbital computing.
  spacecraft_technology.sensors_payloads: Sensors & Payloads — Detectors, antennas and instrument engineering. Space optics belongs in optics_photonics.
  spacecraft_technology.optics_photonics: Space Optics & Photonics — Telescopes, mirrors, lasers and precision optical hardware for space payloads.
  spacecraft_technology.small_satellites: Small Satellites — CubeSat platforms, miniaturisation and low-cost missions.
  astrodynamics_gnc: Astrodynamics & Control — Motion, navigation and control of spacecraft.
  astrodynamics_gnc.orbital_mechanics: Orbital Mechanics & Trajectories — Mission trajectories, orbit determination and constellation design.
  astrodynamics_gnc.guidance_control: Guidance, Navigation & Control — Attitude control, relative navigation, formation flying and landing guidance.
  autonomy_robotics: Autonomy & Robotics — Systems that act with limited human control.
  autonomy_robotics.ai_autonomy: AI & Autonomy — Autonomous planning, fault detection and onboard machine learning. Analysis of Earth images belongs in remote_sensing.data_methods.
  autonomy_robotics.robotics: Space Robotics — Manipulators, rovers, docking and robotic assembly.
  communications: Space Communications — Links, networks and architectures for space.
  communications.radio_frequency: Radio-Frequency & Satellite Networks — Antennas, waveforms, spectrum use and satellite 5G or 6G networks.
  communications.laser_optical: Optical Communications — Laser links between spacecraft and with the ground.
  communications.quantum: Quantum Communications — Quantum key distribution and entanglement links.
  communications.deep_space_networking: Deep-Space & Delay-Tolerant Networking — Protocols and links for long-delay or disrupted communications.
  navigation_pnt: Positioning, Navigation & Timing — Satellite navigation science and technology.
  navigation_pnt.gnss_signals: GNSS Signals & Precise Positioning — Signal design, receivers, corrections and integrity.
  navigation_pnt.resilient_alternative: Resilient & Alternative PNT — Interference, spoofing, low-orbit navigation and lunar navigation.
  mission_systems: Mission & Systems Engineering — Design and operation of complete missions.
  mission_systems.systems_engineering: Systems Engineering & Mission Design — Architecture, optimisation, model-based engineering, cost and reliability.
  mission_systems.launch_systems: Launch Systems — Launch vehicle design and launch operations.
  mission_systems.launch_systems.reusability_recovery: Reuse & Recovery — Propulsive landing, booster recovery and rapid turnaround engineering.
  mission_systems.ground_operations: Ground Systems & Operations — Mission control, scheduling and ground station technology.
  mission_systems.testing_verification: Assembly, Integration & Test — Qualification, environmental testing and AIT engineering for space hardware.
  mission_systems.cybersecurity: Space Cybersecurity — Security of spacecraft, links and ground systems.
  exploration_technology: Exploration & In-Space Technology — Technology for working beyond or in Earth orbit.
  exploration_technology.isru: Space Resources — Prospecting, extraction and use of local materials.
  exploration_technology.surface_habitats: Habitats & Surface Systems — Habitats, construction, architecture, power and mobility on other bodies.
  exploration_technology.servicing_assembly: In-Orbit Servicing & Manufacturing — Servicing, refuelling, assembly and manufacturing in orbit.
  exploration_technology.crew_systems: Crewed Systems — Capsules, spaceplanes, spacesuits, EVA hardware and airlocks.
  space_sustainability: Space Safety & Sustainability — Safe and lasting use of space.
  space_sustainability.debris: Debris Modelling & Removal — Debris environment, mitigation, disposal and removal.
  space_sustainability.situational_awareness: Tracking & Traffic Management — Object tracking, collision avoidance and traffic coordination.
  space_sustainability.environmental_impact: Environmental Impact — Launch and re-entry emissions, life-cycle assessment, and effects on the night sky.
  policy_society: Space Policy, Law & Society — Social science, humanities and legal research about space.
  policy_society.law: Space Law & Governance — Treaties, licensing, liability, spectrum and orbital rights.
  policy_society.policy_security: Policy & Security — National policy, geopolitics, defence and international cooperation.
  policy_society.economics: Space Economics & Business — Markets, investment, impact assessment and business models.
  policy_society.history_ethics: History, Culture & Ethics — History, anthropology, ethics, art and heritage of space activity.
  policy_society.education_communication: Education & Communication Research — Teaching, public engagement and workforce studies.
""",
}

# Facets this taxonomy version supersedes entirely — their nodes are retired.
_RETIRED_FACETS = ('technology', 'adjacent_sector')

import re as _re
_NODE_LINE = _re.compile(r'^\s{2}([a-z0-9_]+(?:\.[a-z0-9_]+)*):\s*(.+?)\s+—\s+(.+?)\s*$')


def parse_facet_text(text: str) -> list[tuple[str, str, str]]:
    """Parse '  path: Label — Definition' lines into (path, label, definition)."""
    nodes = []
    for line in text.splitlines():
        m = _NODE_LINE.match(line)
        if m:
            nodes.append((m.group(1), m.group(2), m.group(3)))
    return nodes


class Command(BaseCommand):
    help = 'Seed the space-industry taxonomy (value-chain v2 + supporting facets).'

    def add_arguments(self, parser):
        parser.add_argument('--overwrite', action='store_true',
                            help='Update label/definition of existing nodes.')
        parser.add_argument('--deprecate-missing', action='store_true',
                            help='Deprecate nodes removed from TAXONOMY_V2 and retire superseded facets.')

    def handle(self, *args, **options):
        total_created = total_updated = total_skipped = total_deprecated = 0

        # ── Legacy structured facets (orbit_regime, research_area, funding_type) ──
        for facet_key, facet_data in FACETS.items():
            taxonomy, t_new = Taxonomy.objects.get_or_create(
                key=facet_key,
                defaults={'version': 1, 'status': 'active'},
            )
            if not t_new and options['overwrite']:
                taxonomy.status = 'active'
                taxonomy.save()

            for path, label, definition, examples in facet_data['nodes']:
                node, n_new = TaxonomyNode.objects.get_or_create(
                    taxonomy=taxonomy,
                    path=path,
                    defaults={'label': label, 'definition': definition, 'examples': examples},
                )
                if n_new:
                    total_created += 1
                elif options['overwrite']:
                    node.label = label
                    node.definition = definition
                    node.examples = examples
                    node.save()
                    total_updated += 1
                else:
                    total_skipped += 1

        # ── Value-chain v2 facets (parsed from verbatim source text) ─────────
        v2_paths: dict[str, set[str]] = {}
        for facet_key, text in TAXONOMY_V2.items():
            taxonomy, _ = Taxonomy.objects.get_or_create(
                key=facet_key,
                defaults={'version': 1, 'status': 'active'},
            )
            if taxonomy.status != 'active':
                taxonomy.status = 'active'
                taxonomy.save()

            nodes = parse_facet_text(text)
            if not nodes:
                self.stdout.write(self.style.WARNING(
                    f'seed_taxonomy: facet {facet_key} parsed to 0 nodes — check source text.'))
                continue
            v2_paths[facet_key] = {p for p, _, _ in nodes}

            for path, label, definition in nodes:
                node, n_new = TaxonomyNode.objects.get_or_create(
                    taxonomy=taxonomy,
                    path=path,
                    defaults={'label': label, 'definition': definition, 'examples': []},
                )
                if n_new:
                    total_created += 1
                elif options['overwrite']:
                    changed = (node.label != label or node.definition != definition)
                    node.label = label
                    node.definition = definition
                    if changed or not node.examples:
                        node.save()
                    if changed:
                        total_updated += 1
                    else:
                        total_skipped += 1
                else:
                    total_skipped += 1

        # ── Deprecate what this taxonomy version supersedes ──────────────────
        if options['deprecate_missing']:
            for facet_key in ('value_chain', 'customer_type', 'maturity', 'research_area'):
                new_paths = v2_paths.get(facet_key, set()) | {'needs_review'}
                taxonomy = Taxonomy.objects.filter(key=facet_key).first()
                if not taxonomy:
                    continue
                stale = taxonomy.nodes.filter(status='active').exclude(path__in=new_paths)
                count = stale.update(status='deprecated')
                total_deprecated += count
            for facet_key in _RETIRED_FACETS:
                taxonomy = Taxonomy.objects.filter(key=facet_key).first()
                if not taxonomy:
                    continue
                taxonomy.status = 'deprecated'
                taxonomy.save(update_fields=['status'])
                count = taxonomy.nodes.filter(status='active').update(status='deprecated')
                total_deprecated += count

        self.stdout.write(self.style.SUCCESS(
            f'seed_taxonomy: {total_created} created, {total_updated} updated, '
            f'{total_skipped} skipped, {total_deprecated} deprecated.'
        ))
