"""What the Cartoon Studio window offers: rooms, moods, shapes. Shared by the server and tools."""

# Characters that are only scenery or extras for scenes; not offered on their own.
HIDDEN = {"interrogation_set", "staffer_a", "staffer_b", "bar_table_set"}

# Drawn rooms a character can be put in (name -> label).
ROOMS = {
    "bedroom": "Bedroom", "studio": "Studio", "classroom": "Classroom", "office": "Office",
    "night_office": "Office at night", "executive": "Executive office", "kitchen": "Kitchen",
    "corner_store": "Corner store", "coin_store": "Shop", "parking_lot": "Parking lot",
    "war_room": "War room", "briefing": "Briefing room", "trading": "Trading floor",
    "night_street": "Street at night", "city": "City", "suburb_night": "Suburb at night",
    "park": "Park", "rooftop": "Rooftop", "stage": "Stage", "backstage": "Backstage",
    "rally": "Rally", "ring": "Wrestling ring", "gym": "Gym", "hospital": "Hospital",
    "hotel_room": "Hotel room", "interrogation": "Interrogation room", "checkpoint": "Checkpoint",
    "elevator": "Elevator", "car_interior": "Inside a car", "bar": "Bar", "study": "Study",
    "jungle": "Jungle", "riverbank": "Riverbank", "ranch": "Ranch", "field": "Field",
    "dawn_field": "Field at dawn", "desert_base": "Desert base", "space": "Outer space",
}
